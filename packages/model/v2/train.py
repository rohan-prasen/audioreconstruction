from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path

import click
import torch
from rich.console import Console
from torch.utils.data import DataLoader

from model.tracking import gan_run
from model.v1.losses import (
    discriminator_loss,
    feature_matching_loss,
    generator_adversarial_loss,
)
from model.v1.utils import set_seed
from model.v2.checkpoint import load_v2_checkpoint, save_v2_checkpoint
from model.v2.config import (
    CHECKPOINTS_V2_DIR,
    DataV2Config,
    ModelV2Config,
    TrainV2Config,
)
from model.v2.dataset import build_v2_splits
from model.v2.discriminator import MultiResolutionDiscriminator
from model.v2.generator import GeneratorV2
from model.v2.losses import FidelityLoss
from model.v2.metrics import evaluate_batch_metrics

console = Console()


def get_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _amp_settings(device: torch.device) -> tuple[bool, torch.dtype, bool]:
    if device.type != "cuda":
        return False, torch.float32, False
    if torch.cuda.is_bf16_supported():
        return True, torch.bfloat16, False
    return True, torch.float16, True


def _apply_bitrate_dropout(br_idx: torch.Tensor, dropout: float) -> torch.Tensor:
    if dropout <= 0.0:
        return br_idx
    mask = torch.rand_like(br_idx.float()) < dropout
    return torch.where(mask, torch.zeros_like(br_idx), br_idx)


def train_one_epoch(
    generator: GeneratorV2,
    dataloader: DataLoader,
    opt_g: torch.optim.Optimizer,
    fidelity_loss_fn: FidelityLoss,
    train_cfg: TrainV2Config,
    device: torch.device,
    *,
    discriminator: MultiResolutionDiscriminator | None = None,
    opt_d: torch.optim.Optimizer | None = None,
    use_adv: bool = False,
    scaler: torch.amp.GradScaler | None = None,
    epoch_num: int = 1,
) -> dict[str, float]:
    generator.train()
    if discriminator is not None:
        discriminator.train()

    amp_enabled, amp_dtype, _ = _amp_settings(device)
    totals: dict[str, float] = {
        "g_loss": 0.0,
        "d_loss": 0.0,
        "wave_l1": 0.0,
        "si_sdr_loss": 0.0,
        "spec": 0.0,
        "hf_spec": 0.0,
        "feat": 0.0,
        "adv": 0.0,
    }
    steps = 0
    total_batches = len(dataloader)
    t_epoch = time.monotonic()

    for lossy, lossless, br_idx in dataloader:
        lossy = lossy.to(device, non_blocking=True)
        lossless = lossless.to(device, non_blocking=True)
        br_in = _apply_bitrate_dropout(
            br_idx.to(device, non_blocking=True), train_cfg.bitrate_dropout
        )

        ctx = (
            torch.amp.autocast("cuda", dtype=amp_dtype)
            if amp_enabled
            else nullcontext()
        )

        real_features = None
        d_loss_val = 0.0
        if use_adv and discriminator is not None and opt_d is not None:
            opt_d.zero_grad(set_to_none=True)
            with ctx:
                fake_for_d = generator(lossy, br_in).detach()
                real_logits, real_features = discriminator(lossless)
                fake_logits, _ = discriminator(fake_for_d)
                d_loss = discriminator_loss(real_logits, fake_logits)
            if scaler is not None:
                scaler.scale(d_loss).backward()
                scaler.unscale_(opt_d)
                torch.nn.utils.clip_grad_norm_(
                    discriminator.parameters(), train_cfg.grad_clip_norm
                )
                scaler.step(opt_d)
            else:
                d_loss.backward()
                torch.nn.utils.clip_grad_norm_(
                    discriminator.parameters(), train_cfg.grad_clip_norm
                )
                opt_d.step()
            d_loss_val = float(d_loss.item())

        opt_g.zero_grad(set_to_none=True)
        with ctx:
            fake = generator(lossy, br_in)
            fid = fidelity_loss_fn(fake, lossless, baseline=lossy)
            g_loss = fid["total"]
            adv_val = 0.0
            feat_val = 0.0
            if use_adv and discriminator is not None and real_features is not None:
                fake_logits_g, fake_features_g = discriminator(fake)
                adv_loss = generator_adversarial_loss(fake_logits_g)
                feat_loss = feature_matching_loss(real_features, fake_features_g)
                g_loss = (
                    g_loss
                    + train_cfg.adv_loss_weight * adv_loss
                    + train_cfg.feature_match_weight * feat_loss
                )
                adv_val = float(adv_loss.item())
                feat_val = float(feat_loss.item())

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

        totals["g_loss"] += float(g_loss.item())
        totals["d_loss"] += d_loss_val
        totals["wave_l1"] += float(fid["wave_l1"].item())
        totals["si_sdr_loss"] += float(fid["si_sdr_loss"].item())
        totals["spec"] += float(fid["spec"].item())
        totals["hf_spec"] += float(fid["hf_spec"].item())
        totals["feat"] += feat_val
        totals["adv"] += adv_val
        steps += 1
        if train_cfg.log_interval > 0 and steps % train_cfg.log_interval == 0:
            sec_per_batch = (time.monotonic() - t_epoch) / steps
            print(
                f"  [epoch {epoch_num} | batch {steps}/{total_batches}] "
                f"g={totals['g_loss'] / steps:.3f} "
                f"wave={totals['wave_l1'] / steps:.4f} "
                f"sdrL={totals['si_sdr_loss'] / steps:.2f} "
                f"spec={totals['spec'] / steps:.3f} "
                f"({sec_per_batch:.2f}s/batch)",
                flush=True,
            )

    return {k: v / max(steps, 1) for k, v in totals.items()}


@torch.no_grad()
def validate(
    generator: GeneratorV2,
    fidelity_loss_fn: FidelityLoss,
    dataloader: DataLoader,
    model_cfg: ModelV2Config,
    device: torch.device,
) -> dict[str, float]:
    generator.eval()
    amp_enabled, amp_dtype, _ = _amp_settings(device)
    idx_to_br = {i + 1: br for i, br in enumerate(model_cfg.bitrates)}

    buckets: dict[int, list[dict[str, float]]] = defaultdict(list)
    total_fid = 0.0
    total_spec = 0.0
    steps = 0

    for lossy, lossless, br_idx in dataloader:
        lossy = lossy.to(device, non_blocking=True)
        lossless = lossless.to(device, non_blocking=True)
        br_idx_dev = br_idx.to(device, non_blocking=True)

        ctx = (
            torch.amp.autocast("cuda", dtype=amp_dtype)
            if amp_enabled
            else nullcontext()
        )
        with ctx:
            recon = generator(lossy, br_idx_dev)
            fid = fidelity_loss_fn(recon, lossless, baseline=lossy)

        total_fid += float(fid["total"].item())
        total_spec += float(fid["spec"].item())
        steps += 1

        for i in range(lossy.shape[0]):
            br = idx_to_br.get(int(br_idx[i].item()), 0)
            m = evaluate_batch_metrics(
                lossless[i : i + 1], lossy[i : i + 1], recon[i : i + 1]
            )
            buckets[br].append(m)

    summary: dict[str, float] = {
        "val_loss": total_fid / max(steps, 1),
        "val_spec": total_spec / max(steps, 1),
    }
    all_sdr_deltas: list[float] = []
    all_lsd_deltas: list[float] = []
    all_spec_sims: list[float] = []

    for br in model_cfg.bitrates:
        items = buckets.get(br, [])
        if not items:
            continue
        sdr_d = sum(x["si_sdr_delta"] for x in items) / len(items)
        lsd_d = sum(x["lsd_delta"] for x in items) / len(items)
        sim_r = sum(x["spec_sim_recon"] for x in items) / len(items)
        sim_d = sum(x["spec_sim_delta"] for x in items) / len(items)
        summary[f"val_si_sdr_{br}"] = sum(x["si_sdr_recon"] for x in items) / len(items)
        summary[f"val_si_sdr_delta_{br}"] = sdr_d
        summary[f"val_lsd_{br}"] = sum(x["lsd_recon"] for x in items) / len(items)
        summary[f"val_lsd_delta_{br}"] = lsd_d
        summary[f"val_spec_sim_{br}"] = sim_r
        summary[f"val_spec_sim_delta_{br}"] = sim_d
        all_sdr_deltas.append(sdr_d)
        all_lsd_deltas.append(lsd_d)
        all_spec_sims.append(sim_r)

    if all_sdr_deltas:
        summary["val_si_sdr_delta"] = sum(all_sdr_deltas) / len(all_sdr_deltas)
        summary["val_lsd_delta"] = sum(all_lsd_deltas) / len(all_lsd_deltas)
        summary["val_spec_sim"] = sum(all_spec_sims) / len(all_spec_sims)
    return summary


def run_training(
    model_cfg: ModelV2Config,
    train_cfg: TrainV2Config,
    data_cfg: DataV2Config,
    checkpoint_dir: Path,
    *,
    resume: Path | None = None,
    init_generator: Path | None = None,
    tracker: object | None = None,
    save_checkpoints: bool = True,
    epoch_callback: Callable[[int, dict[str, float]], None] | None = None,
) -> list[dict[str, float]]:
    set_seed(train_cfg.seed)
    device = get_device()
    console.print(
        f"Device: [bold]{device}[/bold] | Mode: {'adversarial' if train_cfg.adversarial else 'fidelity-only'}"
    )

    train_ds, val_ds = build_v2_splits(
        model_cfg,
        data_cfg,
        val_split=train_cfg.val_split,
        seed=train_cfg.seed,
        crops_per_track=train_cfg.crops_per_track,
    )
    console.print(
        f"Train: {len(train_ds.file_stems)} tracks ({len(train_ds)} crops/epoch) | "
        f"Val: {len(val_ds.file_stems)} tracks ({len(val_ds)} bitrate-pairs)"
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

    generator = GeneratorV2(model_cfg).to(device)
    generator.use_checkpointing = train_cfg.use_checkpointing
    discriminator = (
        MultiResolutionDiscriminator(model_cfg.in_channels).to(device)
        if train_cfg.adversarial
        else None
    )

    opt_g = torch.optim.AdamW(
        generator.parameters(),
        lr=train_cfg.lr_generator,
        betas=train_cfg.adam_betas,
        weight_decay=1e-4,
    )
    opt_d = (
        torch.optim.AdamW(
            discriminator.parameters(),
            lr=train_cfg.lr_discriminator,
            betas=train_cfg.adam_betas,
            weight_decay=1e-4,
        )
        if discriminator is not None
        else None
    )

    _, _, use_scaler = _amp_settings(device)
    scaler = torch.amp.GradScaler("cuda") if use_scaler else None
    fidelity_loss_fn = FidelityLoss(
        sample_rate=model_cfg.sample_rate,
        waveform_l1_weight=train_cfg.waveform_l1_weight,
        si_sdr_loss_weight=train_cfg.si_sdr_loss_weight,
        spectral_loss_weight=train_cfg.spectral_loss_weight,
        hf_spectral_weight=train_cfg.hf_spectral_weight,
    ).to(device)
    scheduler_g = torch.optim.lr_scheduler.CosineAnnealingLR(
        opt_g, T_max=max(1, train_cfg.epochs), eta_min=train_cfg.lr_min
    )

    start_epoch = 0
    if resume is not None:
        start_epoch = load_v2_checkpoint(
            resume,
            generator,
            opt_g,
            discriminator=discriminator,
            optimizer_d=opt_d,
        )
        console.print(f"Resumed v2 from epoch {start_epoch}")
    elif init_generator is not None:
        load_v2_checkpoint(init_generator, generator, allow_partial=True)
        console.print(f"Initialized v2 generator weights from {init_generator}")

    if tracker is not None and resume is not None:
        resumed = {
            "resumed_lr_generator": opt_g.param_groups[0]["lr"],
            "start_epoch": start_epoch,
        }
        if opt_d is not None:
            resumed["resumed_lr_discriminator"] = opt_d.param_groups[0]["lr"]
        tracker.log_params(resumed)

    best_score = float("-inf")
    history: list[dict[str, float]] = []

    for epoch in range(start_epoch, train_cfg.epochs):
        use_adv = train_cfg.adversarial and (epoch + 1) > train_cfg.adv_warmup_epochs
        metrics = train_one_epoch(
            generator,
            train_loader,
            opt_g,
            fidelity_loss_fn,
            train_cfg,
            device,
            discriminator=discriminator,
            opt_d=opt_d,
            use_adv=use_adv,
            scaler=scaler,
            epoch_num=epoch + 1,
        )

        metrics["lr_g"] = float(opt_g.param_groups[0]["lr"])
        scheduler_g.step()

        line = (
            f"Epoch {epoch + 1:>4d}/{train_cfg.epochs} | "
            f"G: {metrics['g_loss']:.4f} Wave: {metrics['wave_l1']:.4f} "
            f"SDRL: {metrics['si_sdr_loss']:.2f} "
            f"Spec: {metrics['spec']:.4f} HF: {metrics['hf_spec']:.4f}"
        )
        if use_adv:
            line += f" | D: {metrics['d_loss']:.4f} Adv: {metrics['adv']:.4f}"

        if (epoch + 1) % train_cfg.val_interval == 0:
            val_metrics = validate(
                generator, fidelity_loss_fn, val_loader, model_cfg, device
            )
            metrics.update(val_metrics)
            line += (
                f" | Val: {val_metrics['val_loss']:.4f} "
                f"dSDR: {val_metrics.get('val_si_sdr_delta', 0.0):+.2f}dB "
                f"dLSD: {val_metrics.get('val_lsd_delta', 0.0):+.2f}dB"
            )
            sdr_deltas = [
                val_metrics[f"val_si_sdr_delta_{br}"]
                for br in model_cfg.bitrates
                if f"val_si_sdr_delta_{br}" in val_metrics
            ]
            worst_sdr = min(sdr_deltas) if sdr_deltas else -val_metrics["val_loss"]
            mean_sdr = val_metrics.get("val_si_sdr_delta", worst_sdr)
            mean_lsd = val_metrics.get("val_lsd_delta", 0.0)
            score = worst_sdr + 0.5 * mean_sdr - 0.05 * max(mean_lsd, 0.0)
            val_metrics["val_selection_score"] = score
            metrics["val_selection_score"] = score
            if score > best_score:
                best_score = score
                if save_checkpoints:
                    save_v2_checkpoint(
                        generator,
                        opt_g,
                        epoch + 1,
                        checkpoint_dir / "best",
                        discriminator=discriminator,
                        optimizer_d=opt_d,
                    )
                line += " [green]*best*[/green]"

        if tracker is not None:
            tracker.log_metrics(metrics, step=epoch + 1)
        console.print(line)
        if (epoch + 1) % train_cfg.val_interval == 0:
            for br in model_cfg.bitrates:
                if f"val_si_sdr_{br}" not in metrics:
                    continue
                s_v2 = metrics[f"val_si_sdr_{br}"]
                s_d = metrics[f"val_si_sdr_delta_{br}"]
                l_v2 = metrics[f"val_lsd_{br}"]
                l_d = metrics[f"val_lsd_delta_{br}"]
                sim = metrics[f"val_spec_sim_{br}"]
                print(
                    f"  [{br}k vs FLAC] SI-SDR: {s_v2 - s_d:.2f} -> {s_v2:.2f} dB ({s_d:+.3f}) | "
                    f"LSD: {l_v2 - l_d:.2f} -> {l_v2:.2f} dB ({l_d:+.2f}) | "
                    f"SpecSim: {sim:.3f}%",
                    flush=True,
                )
        history.append(metrics)

        if epoch_callback is not None:
            epoch_callback(epoch + 1, metrics)

        if save_checkpoints and (epoch + 1) % train_cfg.checkpoint_interval == 0:
            save_v2_checkpoint(
                generator,
                opt_g,
                epoch + 1,
                checkpoint_dir / f"epoch_{epoch + 1}",
                discriminator=discriminator,
                optimizer_d=opt_d,
            )

    if save_checkpoints:
        save_v2_checkpoint(
            generator,
            opt_g,
            train_cfg.epochs,
            checkpoint_dir / "final",
            discriminator=discriminator,
            optimizer_d=opt_d,
        )
        model_cfg.save(checkpoint_dir / "config.json")
    console.print("[bold green]v2 training complete.[/bold green]")
    return history


@click.command()
@click.option(
    "--track", is_flag=True, help="Log v2 metrics and errors to local MLflow."
)
@click.option("--epochs", default=100, type=int)
@click.option("--batch-size", default=4, type=int)
@click.option("--crops-per-track", default=4, type=int)
@click.option("--lr", default=2e-4, type=float)
@click.option("--lr-min", default=1e-5, type=float)
@click.option("--waveform-l1-weight", default=6.0, type=float)
@click.option("--si-sdr-loss-weight", default=3.0, type=float)
@click.option("--spectral-loss-weight", default=12.0, type=float)
@click.option("--hf-spectral-weight", default=8.0, type=float)
@click.option(
    "--params-json",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Load tuned hyperparameters from an Optuna JSON file.",
)
@click.option(
    "--no-checkpointing",
    is_flag=True,
    help="Disable gradient checkpointing for faster GPU throughput when VRAM allows.",
)
@click.option("--log-interval", default=50, type=int)
@click.option(
    "--adversarial", is_flag=True, help="Enable WeightNorm MRD GAN loss after warmup."
)
@click.option("--adv-warmup-epochs", default=15, type=int)
@click.option("--adv-loss-weight", default=0.1, type=float)
@click.option("--feature-match-weight", default=2.0, type=float)
@click.option("--val-interval", default=1, type=int)
@click.option("--checkpoint-interval", default=5, type=int)
@click.option("--num-workers", default=4, type=int)
@click.option("--resume", type=click.Path(exists=True, path_type=Path), default=None)
@click.option(
    "--init-generator",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Load pretrained Stage 1 generator weights for Stage 2 fine-tuning.",
)
@click.option(
    "--checkpoint-dir",
    type=click.Path(path_type=Path),
    default=CHECKPOINTS_V2_DIR / "runs" / "waveform",
)
@click.option(
    "--data-lossless",
    type=click.Path(exists=True, path_type=Path),
    default=Path("data/lossless"),
)
@click.option(
    "--data-lossy",
    type=click.Path(exists=True, path_type=Path),
    default=Path("data/lossy"),
)
@click.option(
    "--metadata",
    type=click.Path(exists=True, path_type=Path),
    default=None,
)
def main(
    track: bool,
    epochs: int,
    batch_size: int,
    crops_per_track: int,
    lr: float,
    lr_min: float,
    waveform_l1_weight: float,
    si_sdr_loss_weight: float,
    spectral_loss_weight: float,
    hf_spectral_weight: float,
    params_json: Path | None,
    no_checkpointing: bool,
    log_interval: int,
    adversarial: bool,
    adv_warmup_epochs: int,
    adv_loss_weight: float,
    feature_match_weight: float,
    val_interval: int,
    checkpoint_interval: int,
    num_workers: int,
    resume: Path | None,
    init_generator: Path | None,
    checkpoint_dir: Path,
    data_lossless: Path,
    data_lossy: Path,
    metadata: Path | None,
) -> None:
    tuned: dict[str, float] = {}
    if params_json is not None:
        raw = json.loads(params_json.read_text())
        tuned = raw.get("best_params", raw)

    model_cfg = ModelV2Config()
    train_cfg = TrainV2Config(
        epochs=epochs,
        batch_size=batch_size,
        crops_per_track=crops_per_track,
        lr_generator=float(tuned.get("lr_generator", lr)),
        lr_min=lr_min,
        waveform_l1_weight=float(tuned.get("waveform_l1_weight", waveform_l1_weight)),
        si_sdr_loss_weight=float(tuned.get("si_sdr_loss_weight", si_sdr_loss_weight)),
        spectral_loss_weight=float(
            tuned.get("spectral_loss_weight", spectral_loss_weight)
        ),
        hf_spectral_weight=float(tuned.get("hf_spectral_weight", hf_spectral_weight)),
        use_checkpointing=not no_checkpointing,
        log_interval=log_interval,
        adversarial=adversarial,
        adv_warmup_epochs=adv_warmup_epochs,
        adv_loss_weight=adv_loss_weight,
        feature_match_weight=feature_match_weight,
        val_interval=val_interval,
        checkpoint_interval=checkpoint_interval,
        num_workers=num_workers,
    )
    data_cfg = DataV2Config(
        lossless_dir=data_lossless,
        lossy_dir=data_lossy,
        metadata_path=metadata,
    )

    tracker = None
    if track:
        run_name = "v2-train-adv" if adversarial else "v2-train-fidelity"
        tracker = click.get_current_context().with_resource(gan_run("v2", run_name))
        tracker.log_params(
            asdict(model_cfg)
            | asdict(train_cfg)
            | {
                "bitrates": data_cfg.bitrates,
                "resume": resume,
                "init_generator": init_generator,
            }
        )

    run_training(
        model_cfg,
        train_cfg,
        data_cfg,
        checkpoint_dir,
        resume=resume,
        init_generator=init_generator,
        tracker=tracker,
    )


if __name__ == "__main__":
    main()
