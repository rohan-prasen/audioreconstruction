"""Two-stage Band-Split Complex-STFT Conformer GAN trainer with EMA and single-forward GAN step."""

from __future__ import annotations

import copy
import math
import os
import time
from collections import defaultdict
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path

import click
import torch
from safetensors.torch import load_file, save_file
from torch.utils.data import DataLoader

from model.v1.utils import set_seed
from model.v2.band_split import BandSplitConformerConfig, BandSplitConformerGenerator
from model.v2.config import CHECKPOINTS_V2_DIR
from model.v2.degradation import (
    DeterministicValDataset,
    OnTheFlyDegradationDataset,
    discover_lossless_tracks,
    split_records_by_artist,
)
from model.v2.discriminators import (
    CompositeDiscriminator,
    hinge_discriminator_loss,
    hinge_generator_loss,
    normalized_feature_matching_loss,
)
from model.v2.eval_metrics import evaluate_track_metrics, summarize_profile
from model.v2.mlflow_sync import emit_event, stage_checkpoint_chunks, v2_mlflow_run
from model.v2.spec_losses import V2CompositeLoss
from model.v2.stft import ms_spec_to_waveform, waveform_to_ms_spec


@dataclass(frozen=True)
class TrainGANConfig:
    epochs: int = 60
    batch_size: int = 4
    grad_accum: int = 1
    crops_per_track: int = 8
    clean_prob: float = 0.10
    bandlimit_prob: float = 0.0
    high_bitrate_focus: bool = False
    quiet_boost: bool = False
    mono_narrow_prob: float = 0.0
    lr_generator: float = 3e-4
    lr_min: float = 1e-5
    lr_discriminator: float = 1e-4
    warmup_steps: int = 200
    adam_betas: tuple[float, float] = (0.8, 0.99)
    weight_decay: float = 1e-4
    grad_clip_norm: float = 1.0
    ema_decay: float = 0.999
    complex_weight: float = 20.0
    mr_stft_weight: float = 8.0
    hf_energy_weight: float = 1.0
    inband_l1_weight: float = 20.0
    inband_sisdr_weight: float = 1.5
    identity_weight: float = 25.0
    rel_inband_weight: float = 0.0
    band_rel_weight: float = 0.0
    full_sisdr_weight: float = 0.0
    full_sisdr_margin_db: float = 0.05
    quiet_reg_weight: float = 0.0
    quiet_power_thresh: float = 1e-4
    hf_window_sec: float = 0.25
    hf_overshoot_deadzone_db: float = 0.0
    hf_crop_anchor: bool = False
    hf_19_weight: float = 0.0
    adversarial: bool = False
    d_warmup_epochs: int = 0
    adv_warmup_epochs: int = 0
    adv_ramp_epochs: int = 0
    adv_loss_weight: float = 0.15
    feature_match_weight: float = 2.0
    hf_subband_weights: bool = False
    d_skip_threshold: float = 0.0
    min_clean_snr_db: float = 0.0
    val_interval: int = 1
    checkpoint_interval: int = 5
    val_split: float = 0.2
    num_workers: int = 2
    use_checkpointing: bool = False
    log_interval: int = 40
    seed: int = 42


class ModelEMA:
    """Exponential moving average shadow copy of generator weights with early-step ramp."""

    def __init__(
        self, model: BandSplitConformerGenerator, decay: float = 0.999
    ) -> None:
        self.decay = decay
        self.step_count = 0
        self.module = copy.deepcopy(model).eval()
        for p in self.module.parameters():
            p.requires_grad_(False)

    @torch.no_grad()
    def update(self, model: BandSplitConformerGenerator) -> None:
        self.step_count += 1
        d = min(self.decay, (1.0 + self.step_count) / (10.0 + self.step_count))
        for ema_p, src_p in zip(
            self.module.parameters(), model.parameters(), strict=True
        ):
            ema_p.data.mul_(d).add_(src_p.data, alpha=1.0 - d)
        for ema_b, src_b in zip(self.module.buffers(), model.buffers(), strict=True):
            ema_b.copy_(src_b)


def _amp_settings(device: torch.device) -> tuple[bool, torch.dtype, bool]:
    if device.type != "cuda":
        return False, torch.float32, False
    # Use native hardware bf16 only on Ampere+ (sm_80+); Turing (T4 sm_75) is much faster in fp16
    major, _ = torch.cuda.get_device_capability(device)
    if major >= 8 and torch.cuda.is_bf16_supported():
        return True, torch.bfloat16, False
    return True, torch.float16, True


def _lr_multiplier(
    step: int, warmup_steps: int, total_steps: int, min_ratio: float
) -> float:
    if warmup_steps > 0 and step < warmup_steps:
        return float(step + 1) / float(warmup_steps)
    progress = min(
        1.0,
        max(
            0.0, float(step - warmup_steps) / float(max(1, total_steps - warmup_steps))
        ),
    )
    cosine = 0.5 * (1.0 + math.cos(math.pi * progress))
    return min_ratio + (1.0 - min_ratio) * cosine


def save_gan_checkpoint(
    generator: BandSplitConformerGenerator,
    ema: ModelEMA,
    opt_g: torch.optim.Optimizer,
    epoch: int,
    step: int,
    path: Path,
    *,
    discriminator: CompositeDiscriminator | None = None,
    opt_d: torch.optim.Optimizer | None = None,
) -> None:
    path.mkdir(parents=True, exist_ok=True)
    save_file(generator.state_dict(), path / "generator.safetensors")
    save_file(ema.module.state_dict(), path / "ema_generator.safetensors")
    disc_sd = (
        discriminator.state_dict()
        if discriminator is not None
        else {"_unused": torch.zeros(1, dtype=torch.float32)}
    )
    save_file(disc_sd, path / "discriminator.safetensors")
    state: dict[str, object] = {
        "epoch": epoch,
        "step": step,
        "ema_step_count": ema.step_count,
        "optimizer_g": opt_g.state_dict(),
        "has_discriminator": discriminator is not None,
    }
    if opt_d is not None:
        state["optimizer_d"] = opt_d.state_dict()
    torch.save(state, path / "training_state.pt")
    generator.cfg.save(path / "config.json")

    if os.environ.get("GAN_COLAB_STREAM") == "1":
        kind = "latest" if path.name.startswith("epoch_") else path.name
        emit_event("checkpoint", **stage_checkpoint_chunks(path, kind, epoch))


def load_gan_checkpoint(
    path: Path,
    generator: BandSplitConformerGenerator,
    *,
    ema: ModelEMA | None = None,
    opt_g: torch.optim.Optimizer | None = None,
    discriminator: CompositeDiscriminator | None = None,
    opt_d: torch.optim.Optimizer | None = None,
    prefer_ema: bool = False,
) -> tuple[int, int]:
    gen_file = (
        path / "ema_generator.safetensors"
        if prefer_ema and (path / "ema_generator.safetensors").is_file()
        else path / "generator.safetensors"
    )
    generator.load_state_dict(load_file(gen_file))
    if ema is not None:
        ema_file = path / "ema_generator.safetensors"
        if ema_file.is_file():
            ema.module.load_state_dict(load_file(ema_file))
        else:
            ema.module.load_state_dict(generator.state_dict())

    disc_file = path / "discriminator.safetensors"
    if discriminator is not None and disc_file.is_file():
        sd = load_file(disc_file)
        if "_unused" not in sd:
            discriminator.load_state_dict(sd)

    state_file = path / "training_state.pt"
    if not state_file.is_file():
        return 0, 0
    state = torch.load(state_file, map_location="cpu", weights_only=True)
    if ema is not None and "ema_step_count" in state:
        ema.step_count = int(state["ema_step_count"])
    if opt_g is not None and "optimizer_g" in state:
        opt_g.load_state_dict(state["optimizer_g"])
    if opt_d is not None and "optimizer_d" in state:
        opt_d.load_state_dict(state["optimizer_d"])
    return int(state.get("epoch", 0)), int(state.get("step", 0))


def _selection_score(val_metrics: dict[str, float]) -> float:
    """Rank checkpoints by in-band protection, clamped-LSD closure, and zero HF overshoot."""
    score = 0.0
    score += 2.0 * val_metrics.get("val_inband_si_sdr_delta_128", 0.0)
    score += 1.0 * val_metrics.get("val_inband_si_sdr_delta_v2", 0.0)
    score += 1.0 * val_metrics.get("val_inband_si_sdr_delta_256", 0.0)
    sdr_320 = val_metrics.get("val_inband_si_sdr_delta_320", 0.0)
    score += 2.0 * min(sdr_320, 0.1) - 10.0 * max(0.0, -0.05 - sdr_320)
    # Also reward full-band SI-SDR at 256k/320k so high-bitrate models strictly beat MP3
    score += 2.0 * min(val_metrics.get("val_full_si_sdr_delta_256", 0.0), 0.1)
    score += 3.0 * min(val_metrics.get("val_full_si_sdr_delta_320", 0.0), 0.1)

    # Reward clamped-80dB LSD closure (0..100%)
    lsd_closures = [
        val_metrics[f"val_lsd80_closed_pct_{p}"]
        for p in ("128", "v2", "256", "320")
        if f"val_lsd80_closed_pct_{p}" in val_metrics
    ]
    if lsd_closures:
        score += 0.04 * (sum(lsd_closures) / len(lsd_closures))

    # Reward HF-rich band energy closure and penalize overshoot > +2.0 dB (capped per profile so single outliers don't mask progress)
    hf_closures = [
        val_metrics[k]
        for k in (
            "val_hf16_rich_closed_pct_128",
            "val_hf19_5_rich_closed_pct_128",
            "val_hf19_5_rich_closed_pct_v2",
            "val_hf19_5_rich_closed_pct_256",
            "val_hf19_5_rich_closed_pct_320",
        )
        if k in val_metrics
    ]
    if hf_closures:
        score += 0.03 * (sum(hf_closures) / len(hf_closures))

    for p in ("128", "v2", "256", "320"):
        for b in ("hf16", "hf19_5"):
            over = val_metrics.get(f"val_{b}_max_overshoot_db_{p}", 0.0)
            if over > 2.0:
                score -= 0.15 * min(over - 2.0, 25.0)

    # Penalize clean-FLAC transparency below 50 dB SNR
    clean_snr = val_metrics.get("val_inband_snr_recon_clean", 60.0)
    if clean_snr < 50.0:
        score -= 0.25 * (50.0 - clean_snr)
    return score


def train_one_epoch(
    generator: BandSplitConformerGenerator,
    ema: ModelEMA,
    dataloader: DataLoader,
    opt_g: torch.optim.Optimizer,
    loss_fn: V2CompositeLoss,
    train_cfg: TrainGANConfig,
    device: torch.device,
    *,
    global_step: int,
    total_steps: int,
    discriminator: CompositeDiscriminator | None = None,
    opt_d: torch.optim.Optimizer | None = None,
    use_adv: bool = False,
    d_only: bool = False,
    adv_ramp_start: float = 1.0,
    adv_ramp_end: float = 1.0,
    scaler: torch.amp.GradScaler | None = None,
    epoch_num: int = 1,
) -> tuple[dict[str, float], int]:
    generator.eval() if d_only else generator.train()
    if discriminator is not None:
        discriminator.train()

    amp_enabled, amp_dtype, _ = _amp_settings(device)
    cfg = generator.cfg
    totals: dict[str, float] = defaultdict(float)
    steps = 0
    d_skipped = 0
    total_batches = len(dataloader)
    t0 = time.monotonic()
    min_ratio = train_cfg.lr_min / max(train_cfg.lr_generator, 1e-12)
    disc_weights = (
        discriminator.hf_loss_weights
        if (discriminator is not None and train_cfg.hf_subband_weights)
        else None
    )

    for lossy, clean, cutoff_hz, is_clean in dataloader:
        lossy = lossy.to(device, non_blocking=True)
        clean = clean.to(device, non_blocking=True)
        cutoff_hz = cutoff_hz.to(device, non_blocking=True)
        is_clean = is_clean.to(device, non_blocking=True)
        lossy_mask = ~is_clean.bool()

        if d_only:
            d_ramp = min(1.0, float(steps + 1) / float(min(50, max(1, total_batches))))
            if opt_d is not None:
                for pg in opt_d.param_groups:
                    pg["lr"] = train_cfg.lr_discriminator * d_ramp
        else:
            lr_mult = _lr_multiplier(
                global_step, train_cfg.warmup_steps, total_steps, min_ratio
            )
            for pg in opt_g.param_groups:
                pg["lr"] = train_cfg.lr_generator * lr_mult
            if opt_d is not None:
                for pg in opt_d.param_groups:
                    pg["lr"] = train_cfg.lr_discriminator * lr_mult

        ctx = (
            torch.amp.autocast("cuda", dtype=amp_dtype)
            if amp_enabled
            else nullcontext()
        )

        # Single generator forward shared cleanly across D step (detached) and G step!
        lossy_spec = waveform_to_ms_spec(lossy, cfg.n_fft, cfg.hop_length)
        clean_spec = waveform_to_ms_spec(clean, cfg.n_fft, cfg.hop_length)

        if d_only:
            with torch.no_grad(), ctx:
                fake_spec = generator(lossy_spec)
        else:
            with ctx:
                fake_spec = generator(lossy_spec)
        fake_wave = ms_spec_to_waveform(
            fake_spec,
            length=clean.shape[-1],
            n_fft=cfg.n_fft,
            hop_length=cfg.hop_length,
        )

        # --- Discriminator step (active during both D-warmup and joint adversarial epochs) ---
        d_loss_val = 0.0
        if (use_adv or d_only) and discriminator is not None and opt_d is not None:
            for p in discriminator.parameters():
                p.requires_grad_(True)
            opt_d.zero_grad(set_to_none=True)
            with ctx:
                real_logits, _ = discriminator(clean)
                fake_logits_d, _ = discriminator(fake_wave.detach())
                d_loss = hinge_discriminator_loss(
                    real_logits,
                    fake_logits_d,
                    weights=disc_weights,
                    sample_mask=lossy_mask,
                )
            d_loss_val = float(d_loss.item())
            if not math.isfinite(d_loss_val):
                raise RuntimeError(
                    f"Non-finite d_loss at epoch {epoch_num} step {global_step}"
                )
            # D-collapse damping: skip D update when D is already dominating G (unless in D-only warmup)
            skip_d = (
                not d_only
                and train_cfg.d_skip_threshold > 0.0
                and d_loss_val < train_cfg.d_skip_threshold
            )
            if skip_d or not lossy_mask.any():
                d_skipped += int(skip_d)
            elif scaler is not None:
                scaler.scale(d_loss).backward()
                scaler.unscale_(opt_d)
                torch.nn.utils.clip_grad_norm_(
                    discriminator.parameters(), train_cfg.grad_clip_norm
                )
                scaler.step(opt_d)
                if d_only:
                    scaler.update()
            else:
                d_loss.backward()
                torch.nn.utils.clip_grad_norm_(
                    discriminator.parameters(), train_cfg.grad_clip_norm
                )
                opt_d.step()

        # --- Generator step (skipped during D-only warmup so untrained D never blasts best-20) ---
        adv_val = 0.0
        feat_val = 0.0
        frac = (steps + 1) / float(max(total_batches, 1))
        adv_scale = adv_ramp_start + (adv_ramp_end - adv_ramp_start) * frac

        if d_only:
            with torch.no_grad(), ctx:
                fid = loss_fn(
                    fake_wave,
                    clean,
                    pred_spec=fake_spec,
                    targ_spec=clean_spec,
                    input_wave=lossy,
                    input_spec=lossy_spec,
                    cutoff_hz=cutoff_hz,
                    is_clean=is_clean,
                )
                g_loss = fid["total"]
        else:
            opt_g.zero_grad(set_to_none=True)
            with ctx:
                fid = loss_fn(
                    fake_wave,
                    clean,
                    pred_spec=fake_spec,
                    targ_spec=clean_spec,
                    input_wave=lossy,
                    input_spec=lossy_spec,
                    cutoff_hz=cutoff_hz,
                    is_clean=is_clean,
                )
                g_loss = fid["total"]
                if (
                    use_adv
                    and discriminator is not None
                    and adv_scale > 0.0
                    and lossy_mask.any()
                ):
                    for p in discriminator.parameters():
                        p.requires_grad_(False)
                    with torch.no_grad():
                        _, real_feats = discriminator(clean)
                    fake_logits_g, fake_feats_g = discriminator(fake_wave)
                    adv_loss = hinge_generator_loss(
                        fake_logits_g, weights=disc_weights, sample_mask=lossy_mask
                    )
                    fm_loss = normalized_feature_matching_loss(
                        real_feats,
                        fake_feats_g,
                        weights=disc_weights,
                        sample_mask=lossy_mask,
                    )
                    g_loss = (
                        g_loss
                        + (train_cfg.adv_loss_weight * adv_scale) * adv_loss
                        + (train_cfg.feature_match_weight * adv_scale) * fm_loss
                    )
                    adv_val = float(adv_loss.item())
                    feat_val = float(fm_loss.item())
                    for p in discriminator.parameters():
                        p.requires_grad_(True)

            if not torch.isfinite(g_loss):
                raise RuntimeError(
                    f"Non-finite g_loss at epoch {epoch_num} step {global_step}"
                )

            if scaler is not None:
                scaler.scale(g_loss).backward()
                scaler.unscale_(opt_g)
                torch.nn.utils.clip_grad_norm_(
                    generator.parameters(), train_cfg.grad_clip_norm
                )
                scaler.step(opt_g)
                scaler.update()
            else:
                g_loss.backward()
                torch.nn.utils.clip_grad_norm_(
                    generator.parameters(), train_cfg.grad_clip_norm
                )
                opt_g.step()

            ema.update(generator)
            global_step += 1

        steps += 1

        totals["g_loss"] += float(g_loss.item())
        totals["d_loss"] += d_loss_val
        totals["complex_l1"] += float(fid["complex_l1"].item())
        totals["mr_stft"] += float(fid["mr_stft"].item())
        totals["hf_energy"] += float(fid["hf_energy"].item())
        totals["inband_l1"] += float(fid["inband_l1"].item())
        totals["inband_sisdr"] += float(fid["inband_sisdr"].item())
        totals["identity"] += float(fid["identity"].item())
        totals["rel_inband"] += float(fid["rel_inband"].item())
        totals["full_sisdr"] += float(fid["full_sisdr"].item())
        totals["quiet_reg"] += float(fid["quiet_reg"].item())
        totals["adv"] += adv_val
        totals["feat"] += feat_val

        if train_cfg.log_interval > 0 and steps % train_cfg.log_interval == 0:
            spb = (time.monotonic() - t0) / steps
            tag = "D-WARMUP" if d_only else f"step {global_step}"
            print(
                f"  [epoch {epoch_num} | batch {steps}/{total_batches} | {tag}] "
                f"g={totals['g_loss'] / steps:.3f} d={totals['d_loss'] / steps:.3f} "
                f"hf={totals['hf_energy'] / steps:.2f} rel={totals['rel_inband'] / steps:.3f} "
                f"fSDR={totals['full_sisdr'] / steps:.3f} qReg={totals['quiet_reg'] / steps:.3f} "
                f"adv={totals['adv'] / steps:.3f} fm={totals['feat'] / steps:.3f} "
                f"({spb:.2f}s/batch)",
                flush=True,
            )

    out = {k: v / max(steps, 1) for k, v in totals.items()}
    out["lr_g"] = float(opt_g.param_groups[0]["lr"])
    out["d_skip_pct"] = 100.0 * d_skipped / float(max(steps, 1))
    return out, global_step


@torch.no_grad()
def validate_gan(
    generator: BandSplitConformerGenerator,
    loss_fn: V2CompositeLoss,
    dataloader: DataLoader,
    device: torch.device,
) -> dict[str, float]:
    generator.eval()
    amp_enabled, amp_dtype, _ = _amp_settings(device)
    cfg = generator.cfg
    buckets: dict[str, list[dict[str, float]]] = defaultdict(list)
    total_loss = 0.0
    steps = 0

    for lossy, clean, cutoff_hz, is_clean, profile_names in dataloader:
        lossy = lossy.to(device, non_blocking=True)
        clean = clean.to(device, non_blocking=True)
        cutoff_hz = cutoff_hz.to(device, non_blocking=True)
        is_clean = is_clean.to(device, non_blocking=True)

        lossy_spec = waveform_to_ms_spec(lossy, cfg.n_fft, cfg.hop_length)
        clean_spec = waveform_to_ms_spec(clean, cfg.n_fft, cfg.hop_length)
        ctx = (
            torch.amp.autocast("cuda", dtype=amp_dtype)
            if amp_enabled
            else nullcontext()
        )
        with ctx:
            pred_spec = generator(lossy_spec)
        pred_wave = ms_spec_to_waveform(
            pred_spec,
            length=clean.shape[-1],
            n_fft=cfg.n_fft,
            hop_length=cfg.hop_length,
        )
        fid = loss_fn(
            pred_wave,
            clean,
            pred_spec=pred_spec,
            targ_spec=clean_spec,
            input_wave=lossy,
            input_spec=lossy_spec,
            cutoff_hz=cutoff_hz,
            is_clean=is_clean,
        )
        total_loss += float(fid["total"].item())
        steps += 1

        clean_cpu = clean.cpu()
        lossy_cpu = lossy.cpu()
        pred_cpu = pred_wave.cpu()
        for i, pname in enumerate(profile_names):
            m = evaluate_track_metrics(
                clean_cpu[i],
                lossy_cpu[i],
                pred_cpu[i],
                profile=str(pname),
                sample_rate=cfg.sample_rate,
                n_fft=cfg.n_fft,
            )
            buckets[str(pname)].append(m)

    summary: dict[str, float] = {"val_loss": total_loss / max(steps, 1)}
    for pname, rows in buckets.items():
        prof_sum = summarize_profile(rows, pname)
        for key in (
            "inband_si_sdr_delta",
            "inband_snr_recon",
            "side_inband_snr_delta",
            "full_si_sdr_delta",
            "lsd80_recon",
            "lsd80_closed_pct",
            "hf16_rich_closed_pct",
            "hf19_5_rich_closed_pct",
            "hf16_max_overshoot_db",
            "hf19_5_max_overshoot_db",
            "mel_ssim_delta",
            "spec_sim_recon",
            "passes",
        ):
            if key in prof_sum:
                summary[f"val_{key}_{pname}"] = float(prof_sum[key])
    summary["val_selection_score"] = _selection_score(summary)
    return summary


def run_gan_training(
    model_cfg: BandSplitConformerConfig,
    train_cfg: TrainGANConfig,
    lossless_dirs: tuple[Path, ...],
    checkpoint_dir: Path,
    *,
    metadata_paths: tuple[Path, ...] = (),
    val_cache_dir: Path | None = None,
    resume: Path | None = None,
    init_generator: Path | None = None,
    tracker: object | None = None,
    disc_fft_sizes: tuple[int, ...] = (512, 1024, 2048),
    disc_periods: tuple[int, ...] = (2, 3, 5, 7, 11),
    verify_ood_exclusion: bool = True,
) -> list[dict[str, float]]:
    set_seed(train_cfg.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(
        f"Device: {device} | Arch: {model_cfg.version} "
        f"(dim={model_cfg.dim}, depth={model_cfg.depth}, bands={model_cfg.n_bands}) | "
        f"Mode: {'Stage-2-GAN' if train_cfg.adversarial else 'Stage-1-Fidelity'}",
        flush=True,
    )

    records = discover_lossless_tracks(
        lossless_dirs,
        metadata_paths=metadata_paths,
        verify_ood_exclusion=verify_ood_exclusion,
    )
    train_recs, val_recs = split_records_by_artist(
        records, val_split=train_cfg.val_split, seed=train_cfg.seed
    )
    print(
        f"Tracks: {len(train_recs)} train ({len(train_recs) * train_cfg.crops_per_track} crops/epoch) | "
        f"{len(val_recs)} val ({len(val_recs) * 5} deterministic pairs)",
        flush=True,
    )

    train_ds = OnTheFlyDegradationDataset(
        train_recs,
        sample_rate=model_cfg.sample_rate,
        segment_length=model_cfg.segment_length,
        crops_per_track=train_cfg.crops_per_track,
        clean_prob=train_cfg.clean_prob,
        bandlimit_prob=train_cfg.bandlimit_prob,
        high_bitrate_focus=train_cfg.high_bitrate_focus,
        quiet_boost=train_cfg.quiet_boost,
        mono_narrow_prob=train_cfg.mono_narrow_prob,
    )
    val_ds = DeterministicValDataset(
        val_recs,
        sample_rate=model_cfg.sample_rate,
        segment_length=model_cfg.segment_length,
        cache_dir=val_cache_dir,
    )

    pin = device.type == "cuda"
    train_loader = DataLoader(
        train_ds,
        batch_size=train_cfg.batch_size,
        shuffle=True,
        num_workers=train_cfg.num_workers,
        pin_memory=pin,
        drop_last=len(train_ds) >= train_cfg.batch_size,
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=train_cfg.batch_size,
        shuffle=False,
        num_workers=train_cfg.num_workers,
        pin_memory=pin,
    )

    generator = BandSplitConformerGenerator(model_cfg).to(device)
    generator.use_checkpointing = train_cfg.use_checkpointing
    ema = ModelEMA(generator, decay=train_cfg.ema_decay)

    discriminator = (
        CompositeDiscriminator(
            sample_rate=model_cfg.sample_rate,
            fft_sizes=disc_fft_sizes,
            periods=disc_periods,
        ).to(device)
        if train_cfg.adversarial
        else None
    )

    g_params = sum(p.numel() for p in generator.parameters())
    d_params = (
        sum(p.numel() for p in discriminator.parameters()) if discriminator else 0
    )
    print(
        f"Params: Generator={g_params / 1e6:.2f}M, Discriminator={d_params / 1e6:.2f}M",
        flush=True,
    )

    opt_g = torch.optim.AdamW(
        generator.parameters(),
        lr=train_cfg.lr_generator,
        betas=train_cfg.adam_betas,
        weight_decay=train_cfg.weight_decay,
    )
    opt_d = (
        torch.optim.AdamW(
            discriminator.parameters(),
            lr=train_cfg.lr_discriminator,
            betas=train_cfg.adam_betas,
            weight_decay=train_cfg.weight_decay,
        )
        if discriminator is not None
        else None
    )

    _, _, use_scaler = _amp_settings(device)
    scaler = torch.amp.GradScaler("cuda") if use_scaler else None

    loss_fn = V2CompositeLoss(
        sample_rate=model_cfg.sample_rate,
        n_fft=model_cfg.n_fft,
        hop_length=model_cfg.hop_length,
        compression_eps=model_cfg.compression_eps,
        complex_weight=train_cfg.complex_weight,
        mr_stft_weight=train_cfg.mr_stft_weight,
        hf_energy_weight=train_cfg.hf_energy_weight,
        inband_l1_weight=train_cfg.inband_l1_weight,
        inband_sisdr_weight=train_cfg.inband_sisdr_weight,
        identity_weight=train_cfg.identity_weight,
        rel_inband_weight=train_cfg.rel_inband_weight,
        band_rel_weight=train_cfg.band_rel_weight,
        full_sisdr_weight=train_cfg.full_sisdr_weight,
        full_sisdr_margin_db=train_cfg.full_sisdr_margin_db,
        quiet_reg_weight=train_cfg.quiet_reg_weight,
        quiet_power_thresh=train_cfg.quiet_power_thresh,
        hf_window_sec=train_cfg.hf_window_sec,
        hf_overshoot_deadzone_db=train_cfg.hf_overshoot_deadzone_db,
        hf_crop_anchor=train_cfg.hf_crop_anchor,
        hf_19_weight=train_cfg.hf_19_weight,
    ).to(device)

    start_epoch, global_step = 0, 0
    if resume is not None:
        start_epoch, global_step = load_gan_checkpoint(
            resume,
            generator,
            ema=ema,
            opt_g=opt_g,
            discriminator=discriminator,
            opt_d=opt_d,
        )
        print(f"Resumed from epoch {start_epoch}, step {global_step}", flush=True)
    elif init_generator is not None:
        load_gan_checkpoint(
            init_generator,
            generator,
            ema=ema,
            discriminator=discriminator,
            prefer_ema=True,
        )
        # Keep EMA smooth (d >= 0.99) when warm-starting Stage 2/2.5 from a converged checkpoint
        ema.step_count = 1000
        has_d = (
            discriminator is not None
            and (init_generator / "discriminator.safetensors").is_file()
            and "_unused" not in load_file(init_generator / "discriminator.safetensors")
        )
        print(
            f"Initialized generator + EMA{' + discriminator' if has_d else ''} from {init_generator}",
            flush=True,
        )

    g_epochs = max(
        1,
        train_cfg.epochs - (train_cfg.d_warmup_epochs if train_cfg.adversarial else 0),
    )
    total_steps = max(1, g_epochs * max(1, len(train_loader)))
    best_score = float("-inf")
    history: list[dict[str, float]] = []

    for epoch in range(start_epoch, train_cfg.epochs):
        ep_idx = epoch + 1
        d_only = train_cfg.adversarial and ep_idx <= train_cfg.d_warmup_epochs
        adv_start_ep = max(train_cfg.adv_warmup_epochs, train_cfg.d_warmup_epochs)
        use_adv = train_cfg.adversarial and (not d_only) and ep_idx > adv_start_ep
        if use_adv and train_cfg.adv_ramp_epochs > 0:
            ramp_ep = ep_idx - adv_start_ep
            adv_ramp_start = min(
                1.0, max(0.0, (ramp_ep - 1) / float(train_cfg.adv_ramp_epochs))
            )
            adv_ramp_end = min(
                1.0, max(0.0, ramp_ep / float(train_cfg.adv_ramp_epochs))
            )
        else:
            adv_ramp_start, adv_ramp_end = 1.0, 1.0

        metrics, global_step = train_one_epoch(
            generator,
            ema,
            train_loader,
            opt_g,
            loss_fn,
            train_cfg,
            device,
            global_step=global_step,
            total_steps=total_steps,
            discriminator=discriminator,
            opt_d=opt_d,
            use_adv=use_adv,
            d_only=d_only,
            adv_ramp_start=adv_ramp_start,
            adv_ramp_end=adv_ramp_end,
            scaler=scaler,
            epoch_num=ep_idx,
        )

        line = (
            f"Epoch {ep_idx:>3d}/{train_cfg.epochs} | "
            f"G: {metrics['g_loss']:.3f} Cmp: {metrics['complex_l1']:.4f} "
            f"STFT: {metrics['mr_stft']:.3f} HF: {metrics['hf_energy']:.2f} "
            f"ID: {metrics['identity']:.4f}"
        )
        if use_adv or d_only:
            line += (
                f" | D: {metrics['d_loss']:.3f} (skip:{metrics['d_skip_pct']:.0f}%) "
                f"Adv: {metrics['adv']:.3f} FM: {metrics['feat']:.3f}"
            )
            if d_only:
                line += " [D-WARMUP]"

        if ep_idx % train_cfg.val_interval == 0:
            val_metrics = validate_gan(ema.module, loss_fn, val_loader, device)
            metrics.update(val_metrics)
            score = val_metrics["val_selection_score"]
            clean_snr = val_metrics.get("val_inband_snr_recon_clean", 100.0)
            line += (
                f" | ValScore: {score:+.3f} "
                f"128dSDR:{val_metrics.get('val_inband_si_sdr_delta_128', 0.0):+.2f} "
                f"256fSDR:{val_metrics.get('val_full_si_sdr_delta_256', 0.0):+.3f} "
                f"320fSDR:{val_metrics.get('val_full_si_sdr_delta_320', 0.0):+.3f} "
                f"cleanSNR:{clean_snr:.1f}dB"
            )
            if (not d_only) and score > best_score:
                best_score = score
                save_gan_checkpoint(
                    generator,
                    ema,
                    opt_g,
                    ep_idx,
                    global_step,
                    checkpoint_dir / "best",
                    discriminator=discriminator,
                    opt_d=opt_d,
                )
                line += " *best*"

            if tracker is not None:
                tracker.log_metrics(metrics, step=ep_idx)
            print(line, flush=True)
            history.append(metrics)

            if (
                not d_only
                and train_cfg.min_clean_snr_db > 0.0
                and clean_snr < train_cfg.min_clean_snr_db
            ):
                raise RuntimeError(
                    f"Clean FLAC SNR guardrail breached at epoch {ep_idx}: "
                    f"{clean_snr:.2f} dB < {train_cfg.min_clean_snr_db:.1f} dB"
                )
        else:
            if tracker is not None:
                tracker.log_metrics(metrics, step=ep_idx)
            print(line, flush=True)
            history.append(metrics)

        if ep_idx % train_cfg.checkpoint_interval == 0:
            save_gan_checkpoint(
                generator,
                ema,
                opt_g,
                ep_idx,
                global_step,
                checkpoint_dir / f"epoch_{ep_idx}",
                discriminator=discriminator,
                opt_d=opt_d,
            )

    save_gan_checkpoint(
        generator,
        ema,
        opt_g,
        train_cfg.epochs,
        global_step,
        checkpoint_dir / "final",
        discriminator=discriminator,
        opt_d=opt_d,
    )
    return history


@click.command()
@click.option("--track", is_flag=True, help="Log run to MLflow (or stream on Colab).")
@click.option("--run-name", default=None, type=str)
@click.option("--epochs", default=60, type=int)
@click.option("--batch-size", default=4, type=int)
@click.option("--crops-per-track", default=8, type=int)
@click.option("--dim", default=192, type=int)
@click.option("--depth", default=8, type=int)
@click.option("--heads", default=6, type=int)
@click.option("--frame-gate-power", default=0.0, type=float)
@click.option("--side-gate-ratio", default=0.0, type=float)
@click.option("--lr", default=3e-4, type=float)
@click.option("--lr-min", default=1e-5, type=float)
@click.option("--lr-d", default=1e-4, type=float)
@click.option("--ema-decay", default=0.999, type=float)
@click.option("--warmup-steps", default=200, type=int)
@click.option("--adversarial", is_flag=True)
@click.option("--d-warmup-epochs", default=0, type=int)
@click.option("--adv-warmup-epochs", default=0, type=int)
@click.option("--adv-ramp-epochs", default=0, type=int)
@click.option("--adv-loss-weight", default=0.15, type=float)
@click.option("--feature-match-weight", default=2.0, type=float)
@click.option("--hf-subband-weights", is_flag=True)
@click.option("--d-skip-threshold", default=0.0, type=float)
@click.option("--min-clean-snr", default=0.0, type=float)
@click.option("--high-bitrate-focus", is_flag=True)
@click.option("--quiet-boost", is_flag=True)
@click.option("--mono-narrow-prob", default=0.0, type=float)
@click.option("--bandlimit-prob", default=0.0, type=float)
@click.option("--hf-energy-weight", default=1.0, type=float)
@click.option("--hf-overshoot-deadzone", default=0.0, type=float)
@click.option("--hf-crop-anchor", is_flag=True)
@click.option("--hf-19-weight", default=0.0, type=float)
@click.option("--rel-inband-weight", default=0.0, type=float)
@click.option("--band-rel-weight", default=0.0, type=float)
@click.option("--full-sisdr-weight", default=0.0, type=float)
@click.option("--full-sisdr-margin", default=0.05, type=float)
@click.option("--quiet-reg-weight", default=0.0, type=float)
@click.option("--quiet-power-thresh", default=1e-4, type=float)
@click.option("--init-from-tag", default=None, type=str)
@click.option(
    "--checkpointing", is_flag=True, help="Enable gradient checkpointing to save VRAM."
)
@click.option("--val-interval", default=1, type=int)
@click.option("--checkpoint-interval", default=5, type=int)
@click.option("--num-workers", default=2, type=int)
@click.option("--log-interval", default=40, type=int)
@click.option("--resume", type=click.Path(exists=True, path_type=Path), default=None)
@click.option(
    "--init-generator", type=click.Path(exists=True, path_type=Path), default=None
)
@click.option(
    "--checkpoint-dir",
    type=click.Path(path_type=Path),
    default=CHECKPOINTS_V2_DIR / "runs" / "conformer",
)
@click.option(
    "--lossless-dir",
    "lossless_dirs",
    multiple=True,
    type=click.Path(exists=True, path_type=Path),
    required=True,
)
@click.option(
    "--metadata",
    "metadata_paths",
    multiple=True,
    type=click.Path(exists=True, path_type=Path),
)
@click.option("--val-cache-dir", type=click.Path(path_type=Path), default=None)
def main(
    track: bool,
    run_name: str | None,
    epochs: int,
    batch_size: int,
    crops_per_track: int,
    dim: int,
    depth: int,
    heads: int,
    frame_gate_power: float,
    side_gate_ratio: float,
    lr: float,
    lr_min: float,
    lr_d: float,
    ema_decay: float,
    warmup_steps: int,
    adversarial: bool,
    d_warmup_epochs: int,
    adv_warmup_epochs: int,
    adv_ramp_epochs: int,
    adv_loss_weight: float,
    feature_match_weight: float,
    hf_subband_weights: bool,
    d_skip_threshold: float,
    min_clean_snr: float,
    high_bitrate_focus: bool,
    quiet_boost: bool,
    mono_narrow_prob: float,
    bandlimit_prob: float,
    hf_energy_weight: float,
    hf_overshoot_deadzone: float,
    hf_crop_anchor: bool,
    hf_19_weight: float,
    rel_inband_weight: float,
    band_rel_weight: float,
    full_sisdr_weight: float,
    full_sisdr_margin: float,
    quiet_reg_weight: float,
    quiet_power_thresh: float,
    init_from_tag: str | None,
    checkpointing: bool,
    val_interval: int,
    checkpoint_interval: int,
    num_workers: int,
    log_interval: int,
    resume: Path | None,
    init_generator: Path | None,
    checkpoint_dir: Path,
    lossless_dirs: tuple[Path, ...],
    metadata_paths: tuple[Path, ...],
    val_cache_dir: Path | None,
) -> None:
    model_cfg = BandSplitConformerConfig(
        dim=dim,
        depth=depth,
        heads=heads,
        frame_gate_power=frame_gate_power,
        side_gate_ratio=side_gate_ratio,
    )
    train_cfg = TrainGANConfig(
        epochs=epochs,
        batch_size=batch_size,
        crops_per_track=crops_per_track,
        lr_generator=lr,
        lr_min=lr_min,
        lr_discriminator=lr_d,
        ema_decay=ema_decay,
        warmup_steps=warmup_steps,
        adversarial=adversarial,
        d_warmup_epochs=d_warmup_epochs,
        adv_warmup_epochs=adv_warmup_epochs,
        adv_ramp_epochs=adv_ramp_epochs,
        adv_loss_weight=adv_loss_weight,
        feature_match_weight=feature_match_weight,
        hf_subband_weights=hf_subband_weights,
        d_skip_threshold=d_skip_threshold,
        min_clean_snr_db=min_clean_snr,
        high_bitrate_focus=high_bitrate_focus,
        quiet_boost=quiet_boost,
        mono_narrow_prob=mono_narrow_prob,
        bandlimit_prob=bandlimit_prob,
        hf_energy_weight=hf_energy_weight,
        hf_overshoot_deadzone_db=hf_overshoot_deadzone,
        hf_crop_anchor=hf_crop_anchor,
        hf_19_weight=hf_19_weight,
        rel_inband_weight=rel_inband_weight,
        band_rel_weight=band_rel_weight,
        full_sisdr_weight=full_sisdr_weight,
        full_sisdr_margin_db=full_sisdr_margin,
        quiet_reg_weight=quiet_reg_weight,
        quiet_power_thresh=quiet_power_thresh,
        use_checkpointing=checkpointing,
        val_interval=val_interval,
        checkpoint_interval=checkpoint_interval,
        num_workers=num_workers,
        log_interval=log_interval,
    )

    name = run_name or (
        "v2-conformer-stage2-gan" if adversarial else "v2-conformer-stage1-fid"
    )
    if track:
        run_tags = {"init_from": init_from_tag} if init_from_tag else None
        with v2_mlflow_run(name, version=model_cfg.version, tags=run_tags) as tracker:
            tracker.log_params(
                asdict(model_cfg)
                | asdict(train_cfg)
                | {
                    "lossless_dirs": [str(d) for d in lossless_dirs],
                    "resume": str(resume),
                    "init_generator": str(init_generator),
                }
            )
            run_gan_training(
                model_cfg,
                train_cfg,
                lossless_dirs,
                checkpoint_dir,
                metadata_paths=metadata_paths,
                val_cache_dir=val_cache_dir,
                resume=resume,
                init_generator=init_generator,
                tracker=tracker,
            )
    else:
        run_gan_training(
            model_cfg,
            train_cfg,
            lossless_dirs,
            checkpoint_dir,
            metadata_paths=metadata_paths,
            val_cache_dir=val_cache_dir,
            resume=resume,
            init_generator=init_generator,
        )


if __name__ == "__main__":
    main()
