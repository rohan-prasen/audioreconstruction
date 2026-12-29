from __future__ import annotations

import torch


def si_sdr_db(ref: torch.Tensor, est: torch.Tensor, eps: float = 1e-8) -> torch.Tensor:
    """Scale-invariant SDR in dB per batch item, pooled over stereo channels."""
    ref_f = ref.float().reshape(ref.shape[0], -1)
    est_f = est.float().reshape(est.shape[0], -1)
    ref_z = ref_f - ref_f.mean(dim=-1, keepdim=True)
    est_z = est_f - est_f.mean(dim=-1, keepdim=True)

    dot = (est_z * ref_z).sum(dim=-1, keepdim=True)
    ref_energy = (ref_z * ref_z).sum(dim=-1, keepdim=True) + eps
    proj = (dot / ref_energy) * ref_z
    noise = est_z - proj

    ratio = ((proj * proj).sum(dim=-1) + eps) / ((noise * noise).sum(dim=-1) + eps)
    return 10.0 * torch.log10(ratio)


def log_spectral_distance_db(
    ref: torch.Tensor, est: torch.Tensor, n_fft: int = 2048, eps: float = 1e-8
) -> torch.Tensor:
    """Mean log-spectral distance in dB per batch item (lower is better)."""
    b, c, t = ref.shape
    hop = n_fft // 4
    window = torch.hann_window(n_fft, device=ref.device, dtype=torch.float32)

    ref_mag = torch.stft(
        ref.float().reshape(b * c, t),
        n_fft=n_fft,
        hop_length=hop,
        window=window,
        return_complex=True,
    ).abs()
    est_mag = torch.stft(
        est.float().reshape(b * c, t),
        n_fft=n_fft,
        hop_length=hop,
        window=window,
        return_complex=True,
    ).abs()

    ref_db = 20.0 * torch.log10(ref_mag + eps)
    est_db = 20.0 * torch.log10(est_mag + eps)
    # RMS over frequency bins, mean over time frames and channels
    frame_lsd = torch.sqrt(torch.mean((ref_db - est_db) ** 2, dim=-2) + eps)
    return frame_lsd.reshape(b, c, -1).mean(dim=(1, 2))


def spectrogram_similarity_pct(
    ref: torch.Tensor, est: torch.Tensor, n_fft: int = 2048, eps: float = 1e-8
) -> torch.Tensor:
    """Cosine similarity (%) between stereo STFT magnitude spectrograms."""
    b, c, t = ref.shape
    hop = n_fft // 4
    window = torch.hann_window(n_fft, device=ref.device, dtype=torch.float32)

    ref_mag = (
        torch.stft(
            ref.float().reshape(b * c, t),
            n_fft=n_fft,
            hop_length=hop,
            window=window,
            return_complex=True,
        )
        .abs()
        .reshape(b, -1)
    )
    est_mag = (
        torch.stft(
            est.float().reshape(b * c, t),
            n_fft=n_fft,
            hop_length=hop,
            window=window,
            return_complex=True,
        )
        .abs()
        .reshape(b, -1)
    )

    num = (ref_mag * est_mag).sum(dim=-1)
    denom = (
        torch.sqrt((ref_mag * ref_mag).sum(dim=-1) * (est_mag * est_mag).sum(dim=-1))
        + eps
    )
    return 100.0 * (num / denom)


@torch.no_grad()
def evaluate_batch_metrics(
    ref: torch.Tensor,
    mp3: torch.Tensor,
    recon: torch.Tensor,
    n_fft: int = 2048,
) -> dict[str, float]:
    sdr_mp3 = si_sdr_db(ref, mp3).mean().item()
    sdr_recon = si_sdr_db(ref, recon).mean().item()
    lsd_mp3 = log_spectral_distance_db(ref, mp3, n_fft=n_fft).mean().item()
    lsd_recon = log_spectral_distance_db(ref, recon, n_fft=n_fft).mean().item()
    sim_mp3 = spectrogram_similarity_pct(ref, mp3, n_fft=n_fft).mean().item()
    sim_recon = spectrogram_similarity_pct(ref, recon, n_fft=n_fft).mean().item()
    return {
        "si_sdr_mp3": sdr_mp3,
        "si_sdr_recon": sdr_recon,
        "si_sdr_delta": sdr_recon - sdr_mp3,
        "lsd_mp3": lsd_mp3,
        "lsd_recon": lsd_recon,
        "lsd_delta": lsd_recon - lsd_mp3,
        "spec_sim_mp3": sim_mp3,
        "spec_sim_recon": sim_recon,
        "spec_sim_delta": sim_recon - sim_mp3,
    }
