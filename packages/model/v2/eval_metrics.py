"""Graduation-aligned evaluation metrics for v2 (clamped -80 dB LSD, in-band SNR/SI-SDR, Mel-SSIM, symmetric HF)."""

from __future__ import annotations

import math
from statistics import mean

import torch
import torch.nn.functional as F

from model.v2.metrics import si_sdr_db
from model.v2.spec_losses import lowpass_zero_phase
from model.v2.stft import DEFAULT_N_FFT, DEFAULT_SAMPLE_RATE, stereo_to_mid_side

PROFILE_CUTOFF_HZ: dict[str, float] = {
    "96": 14000.0,
    "128": 15500.0,
    "160": 17000.0,
    "192": 18000.0,
    "v2": 18000.0,
    "256": 18500.0,
    "320": 19500.0,
    "clean": 22050.0,
}


def _mel_filterbank(
    n_fft: int,
    n_mels: int,
    sample_rate: int,
    device: torch.device,
) -> torch.Tensor:
    """Slaney-style triangular mel filterbank of shape (n_mels, n_fft // 2 + 1)."""
    n_freqs = n_fft // 2 + 1
    f_min = 0.0
    f_max = sample_rate * 0.5

    def hz_to_mel(hz: float) -> float:
        return 2595.0 * math.log10(1.0 + hz / 700.0)

    def mel_to_hz(mel: float) -> float:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    mels = torch.linspace(hz_to_mel(f_min), hz_to_mel(f_max), n_mels + 2)
    hz_pts = torch.tensor([mel_to_hz(float(m)) for m in mels], dtype=torch.float32)
    freqs = torch.fft.rfftfreq(n_fft, d=1.0 / sample_rate, dtype=torch.float32)

    fb = torch.zeros(n_mels, n_freqs, dtype=torch.float32)
    for i in range(n_mels):
        left, center, right = hz_pts[i], hz_pts[i + 1], hz_pts[i + 2]
        up = (freqs - left) / max(float(center - left), 1e-8)
        down = (right - freqs) / max(float(right - center), 1e-8)
        fb[i] = torch.minimum(up, down).clamp(min=0.0)
    # Normalize each filter area to prevent HF bias
    norm = fb.sum(dim=-1, keepdim=True).clamp(min=1e-8)
    return (fb / norm).to(device)


def clamped_lsd_db(
    ref: torch.Tensor,
    est: torch.Tensor,
    *,
    n_fft: int = DEFAULT_N_FFT,
    floor_db: float = -80.0,
) -> torch.Tensor:
    """Clamped-floor Log-Spectral Distance in dB per batch item (lower is better).

    Clamps STFT magnitudes to floor_db (default -80 dB) relative to unity, preventing
    artificial -160 dB silence cliffs from inflating LSD improvements.
    """
    b, c, t = ref.shape
    hop = n_fft // 4
    window = torch.hann_window(
        n_fft, periodic=True, device=ref.device, dtype=torch.float32
    )
    pad_mode = "reflect" if t > n_fft // 2 else "constant"
    ref_mag = torch.stft(
        ref.float().reshape(b * c, t),
        n_fft=n_fft,
        hop_length=hop,
        win_length=n_fft,
        window=window,
        center=True,
        pad_mode=pad_mode,
        return_complex=True,
    ).abs()
    est_mag = torch.stft(
        est.float().reshape(b * c, t),
        n_fft=n_fft,
        hop_length=hop,
        win_length=n_fft,
        window=window,
        center=True,
        pad_mode=pad_mode,
        return_complex=True,
    ).abs()

    floor_amp = 10.0 ** (floor_db / 20.0)
    ref_db = 20.0 * torch.log10(ref_mag.clamp(min=floor_amp))
    est_db = 20.0 * torch.log10(est_mag.clamp(min=floor_amp))
    frame_lsd = torch.sqrt(torch.mean((ref_db - est_db).square(), dim=-2) + 1e-12)
    return frame_lsd.reshape(b, c, -1).mean(dim=(1, 2))


def mel_ssim_score(
    ref: torch.Tensor,
    est: torch.Tensor,
    *,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    n_fft: int = DEFAULT_N_FFT,
    n_mels: int = 128,
    floor_db: float = -80.0,
) -> torch.Tensor:
    """2D SSIM over clamped log-mel spectrograms per batch item (range ~[-1, 1], higher is better)."""
    b, c, t = ref.shape
    hop = n_fft // 4
    window = torch.hann_window(
        n_fft, periodic=True, device=ref.device, dtype=torch.float32
    )
    pad_mode = "reflect" if t > n_fft // 2 else "constant"
    fb = _mel_filterbank(n_fft, n_mels, sample_rate, ref.device)
    floor_amp = 10.0 ** (floor_db / 20.0)

    def _to_mel_db(x: torch.Tensor) -> torch.Tensor:
        mag = torch.stft(
            x.float().reshape(b * c, t),
            n_fft=n_fft,
            hop_length=hop,
            win_length=n_fft,
            window=window,
            center=True,
            pad_mode=pad_mode,
            return_complex=True,
        ).abs()
        mel = torch.matmul(fb, mag)  # (B*C, M, Frames)
        db = 20.0 * torch.log10(mel.clamp(min=floor_amp))
        # Scale to [0, 1] over [floor_db, 40 dB] (120 dB dynamic range)
        return ((db - floor_db) / 120.0).clamp(0.0, 1.0).unsqueeze(1)

    x_img = _to_mel_db(ref)
    y_img = _to_mel_db(est)
    k = min(7, x_img.shape[-2], x_img.shape[-1])
    if k % 2 == 0:
        k = max(1, k - 1)
    pad = k // 2

    mu_x = F.avg_pool2d(x_img, k, stride=1, padding=pad)
    mu_y = F.avg_pool2d(y_img, k, stride=1, padding=pad)
    sigma_x = F.avg_pool2d(x_img * x_img, k, stride=1, padding=pad) - mu_x * mu_x
    sigma_y = F.avg_pool2d(y_img * y_img, k, stride=1, padding=pad) - mu_y * mu_y
    sigma_xy = F.avg_pool2d(x_img * y_img, k, stride=1, padding=pad) - mu_x * mu_y

    c1 = 0.01**2
    c2 = 0.03**2
    num = (2.0 * mu_x * mu_y + c1) * (2.0 * sigma_xy + c2)
    den = (mu_x * mu_x + mu_y * mu_y + c1) * (
        sigma_x.clamp(min=0.0) + sigma_y.clamp(min=0.0) + c2
    )
    ssim_map = num / den.clamp(min=1e-12)
    return ssim_map.reshape(b, c, -1).mean(dim=(1, 2))


def _snr_db(ref: torch.Tensor, est: torch.Tensor, eps: float = 1e-10) -> float:
    sig = float(ref.float().square().sum().item())
    err = float((ref.float() - est.float()).square().sum().item())
    return 10.0 * math.log10((sig + eps) / (err + eps))


@torch.no_grad()
def evaluate_track_metrics(
    ref: torch.Tensor,
    mp3: torch.Tensor,
    recon: torch.Tensor,
    *,
    profile: str,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    n_fft: int = DEFAULT_N_FFT,
    floor_db: float = -80.0,
) -> dict[str, float]:
    """Compute all graduation metrics for one stereo track (2, T) under a bitrate/codec profile."""
    if ref.ndim != 2 or mp3.ndim != 2 or recon.ndim != 2:
        raise ValueError("Expected stereo tracks of shape (2, T)")
    min_len = min(ref.shape[-1], mp3.shape[-1], recon.shape[-1])
    ref = ref[:, :min_len].float()
    mp3 = mp3[:, :min_len].float()
    recon = recon[:, :min_len].float()

    key = str(profile).lower()
    cutoff = PROFILE_CUTOFF_HZ.get(key, 15500.0)
    cut_t = torch.tensor([cutoff], device=ref.device)

    ref_b, mp3_b, rec_b = ref.unsqueeze(0), mp3.unsqueeze(0), recon.unsqueeze(0)
    ref_in = lowpass_zero_phase(ref_b, cut_t, sample_rate)
    mp3_in = lowpass_zero_phase(mp3_b, cut_t, sample_rate)
    rec_in = lowpass_zero_phase(rec_b, cut_t, sample_rate)

    # Mid/Side in-band Side SNR tracks stereo collapse recovery
    ref_side_in = stereo_to_mid_side(ref_in)[:, 1:2]
    mp3_side_in = stereo_to_mid_side(mp3_in)[:, 1:2]
    rec_side_in = stereo_to_mid_side(rec_in)[:, 1:2]

    # Streamed STFT statistics for clamped-80dB LSD, SpecSim, and HF band energy
    waves = torch.stack((ref, mp3, recon), dim=0)  # (3, 2, T)
    hop = n_fft // 4
    pad_mode = "reflect" if min_len > n_fft // 2 else "constant"
    frames = F.pad(waves, (n_fft // 2, n_fft // 2), mode=pad_mode).unfold(
        -1, n_fft, hop
    )
    window = torch.hann_window(n_fft, periodic=True, device=ref.device)
    freqs = torch.fft.rfftfreq(n_fft, d=1.0 / sample_rate, device=ref.device)
    b16 = (freqs >= 16000.0) & (freqs < 20000.0)
    b19 = (freqs >= 19500.0) & (freqs < 22050.0)
    floor_amp = 10.0 ** (floor_db / 20.0)

    acc_device = ref.device if ref.device.type == "cuda" else torch.device("cpu")
    energy = torch.zeros(3, 2, dtype=torch.float64, device=acc_device)
    total_power = torch.zeros(3, dtype=torch.float64, device=acc_device)
    dot = torch.zeros(2, dtype=torch.float64, device=acc_device)
    lsd_sum = torch.zeros(2, dtype=torch.float64, device=acc_device)
    n_frame_ch = frames.size(1) * frames.size(2)

    for block in frames.split(512, dim=2):
        mag = torch.fft.rfft(block * window).abs()
        db = 20.0 * torch.log10(mag.clamp(min=floor_amp))
        lsd_sum += (
            ((db[1:] - db[0]).square().mean(-1) + 1e-12)
            .sqrt()
            .sum((1, 2))
            .to(device=acc_device, dtype=torch.float64)
        )
        dot += (
            (mag[1:] * mag[0]).sum((1, 2, 3)).to(device=acc_device, dtype=torch.float64)
        )
        total_power += (
            mag.square().sum((1, 2, 3)).to(device=acc_device, dtype=torch.float64)
        )
        energy[:, 0] += (
            mag[..., b16]
            .square()
            .sum((1, 2, 3))
            .to(device=acc_device, dtype=torch.float64)
        )
        energy[:, 1] += (
            mag[..., b19]
            .square()
            .sum((1, 2, 3))
            .to(device=acc_device, dtype=torch.float64)
        )

    eps = 1e-12
    orig_hf16_rel = 10.0 * math.log10(
        (energy[0, 0].item() + eps) / (total_power[0].item() + eps)
    )
    orig_hf19_rel = 10.0 * math.log10(
        (energy[0, 1].item() + eps) / (total_power[0].item() + eps)
    )

    out: dict[str, float] = {
        "orig_hf16_rel_db": orig_hf16_rel,
        "orig_hf19_5_rel_db": orig_hf19_rel,
        "inband_si_sdr_mp3": float(si_sdr_db(ref_in, mp3_in).item()),
        "inband_si_sdr_recon": float(si_sdr_db(ref_in, rec_in).item()),
        "inband_snr_mp3": _snr_db(ref_in, mp3_in),
        "inband_snr_recon": _snr_db(ref_in, rec_in),
        "side_inband_snr_mp3": _snr_db(ref_side_in, mp3_side_in),
        "side_inband_snr_recon": _snr_db(ref_side_in, rec_side_in),
        "full_si_sdr_mp3": float(si_sdr_db(ref_b, mp3_b).item()),
        "full_si_sdr_recon": float(si_sdr_db(ref_b, rec_b).item()),
        "mel_ssim_mp3": float(
            mel_ssim_score(ref_b, mp3_b, sample_rate=sample_rate, n_fft=n_fft).item()
        ),
        "mel_ssim_recon": float(
            mel_ssim_score(ref_b, rec_b, sample_rate=sample_rate, n_fft=n_fft).item()
        ),
    }
    for i, label in enumerate(("mp3", "recon")):
        out[f"lsd80_{label}"] = float(lsd_sum[i].item() / max(n_frame_ch, 1))
        out[f"spec_sim_{label}"] = float(
            100.0
            * dot[i].item()
            / (math.sqrt(total_power[i + 1].item() * total_power[0].item()) + eps)
        )
        out[f"hf16_{label}"] = 10.0 * math.log10(
            (energy[i + 1, 0].item() + eps) / (energy[0, 0].item() + eps)
        )
        out[f"hf19_5_{label}"] = 10.0 * math.log10(
            (energy[i + 1, 1].item() + eps) / (energy[0, 1].item() + eps)
        )

    for metric in (
        "inband_si_sdr",
        "inband_snr",
        "side_inband_snr",
        "full_si_sdr",
        "lsd80",
        "spec_sim",
        "mel_ssim",
        "hf16",
        "hf19_5",
    ):
        out[f"{metric}_delta"] = out[f"{metric}_recon"] - out[f"{metric}_mp3"]
    return out


def summarize_profile(rows: list[dict[str, float]], profile: str) -> dict[str, float]:
    """Aggregate per-track metrics and compute exact DESIGN.md Section 5 gate pass flags."""
    if not rows:
        raise ValueError("Cannot summarize empty metric rows")
    key = str(profile).lower()
    summary = {k: mean(r[k] for r in rows) for k in rows[0]}

    # Clamped -80 dB LSD gap closure (skip division by ~0 on clean pass-through)
    if key == "clean":
        summary["lsd80_closed_pct"] = 100.0
    else:
        lsd_base = sum(abs(r["lsd80_mp3"]) for r in rows)
        lsd_err = sum(abs(r["lsd80_recon"]) for r in rows)
        summary["lsd80_closed_pct"] = (
            100.0 * (1.0 - lsd_err / lsd_base) if lsd_base > 0 else 0.0
        )

    # Symmetric HF energy closure on HF-rich tracks (orig_hf_rel > -55 dB) + max overshoot on ALL tracks
    for band, rel_key in (
        ("hf16", "orig_hf16_rel_db"),
        ("hf19_5", "orig_hf19_5_rel_db"),
    ):
        rich = [r for r in rows if r[rel_key] > -55.0]
        if rich:
            base = sum(abs(r[f"{band}_mp3"]) for r in rich)
            err = sum(abs(r[f"{band}_recon"]) for r in rich)
            summary[f"{band}_rich_closed_pct"] = (
                100.0 * (1.0 - err / base) if base > 0 else 100.0
            )
        else:
            summary[f"{band}_rich_closed_pct"] = 100.0
        summary[f"{band}_max_overshoot_db"] = max(
            max(0.0, r[f"{band}_recon"]) for r in rows
        )

    if key == "clean":
        summary["passes"] = float(int(summary["inband_snr_recon"] > 50.0))
        return summary

    if key == "128":
        inband_ok = summary["inband_si_sdr_delta"] > 0.15
    elif key in ("v2", "192", "256"):
        inband_ok = summary["inband_si_sdr_delta"] >= 0.0
    else:
        inband_ok = summary["inband_si_sdr_delta"] >= -0.05

    lsd_ok = summary["lsd80_closed_pct"] >= 50.0
    hf_overshoot_ok = (
        summary["hf16_max_overshoot_db"] <= 2.0
        and summary["hf19_5_max_overshoot_db"] <= 2.0
    )
    hf_closure_ok = summary["hf19_5_rich_closed_pct"] >= 50.0 and (
        key != "128" or summary["hf16_rich_closed_pct"] >= 50.0
    )
    sim_ok = (
        summary["spec_sim_recon"] > 99.0
        and summary["spec_sim_delta"] > 0.0
        and summary["mel_ssim_delta"] > 0.0
    )

    summary["gate_inband"] = float(int(inband_ok))
    summary["gate_lsd80"] = float(int(lsd_ok))
    summary["gate_hf_overshoot"] = float(int(hf_overshoot_ok))
    summary["gate_hf_closure"] = float(int(hf_closure_ok))
    summary["gate_similarity"] = float(int(sim_ok))
    summary["passes"] = float(
        int(inband_ok and lsd_ok and hf_overshoot_ok and hf_closure_ok and sim_ok)
    )
    return summary
