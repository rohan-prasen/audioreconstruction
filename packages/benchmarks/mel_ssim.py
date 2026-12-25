"""Mel-spectrogram SSIM between two audio files, after time alignment.

Usage: python -m benchmarks.mel_ssim reference degraded

Custom metric, kept for continuity: per channel, log mel-spectrograms
(128 mels, n_fft=2048, hop=512), SSIM computed per mel band over time
and averaged. Range roughly -1..1, higher is closer. It is not a
standardised perceptual metric and is not used in the README benchmark;
prefer LSD + per-band error (eval_flac) and listening.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

try:
    from benchmarks.metrics import SAMPLE_RATE, _stft, align_pair, load_audio
except ImportError:
    from metrics import SAMPLE_RATE, _stft, align_pair, load_audio


def _mel_filterbank(sr: int, n_fft: int, n_mels: int = 128) -> np.ndarray:
    def hz_to_mel(f: np.ndarray) -> np.ndarray:
        return 2595 * np.log10(1 + f / 700)

    def mel_to_hz(m: np.ndarray) -> np.ndarray:
        return 700 * (10 ** (m / 2595) - 1)

    points = mel_to_hz(
        np.linspace(hz_to_mel(np.array(0.0)), hz_to_mel(np.array(sr / 2)), n_mels + 2)
    )
    bins = np.floor((n_fft + 1) * points / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1))
    for i in range(n_mels):
        lo, mid, hi = bins[i], bins[i + 1], bins[i + 2]
        if mid > lo:
            fb[i, lo:mid] = (np.arange(lo, mid) - lo) / (mid - lo)
        if hi > mid:
            fb[i, mid:hi] = (hi - np.arange(mid, hi)) / (hi - mid)
    return fb


def _ssim_1d(x: np.ndarray, y: np.ndarray) -> float:
    c1, c2 = 0.01**2, 0.03**2  # inputs are normalised to ~[0, 1]
    mu_x, mu_y = x.mean(), y.mean()
    var_x, var_y = x.var(), y.var()
    cov = float(((x - mu_x) * (y - mu_y)).mean())
    num = (2 * mu_x * mu_y + c1) * (2 * cov + c2)
    den = (mu_x**2 + mu_y**2 + c1) * (var_x + var_y + c2)
    return float(num / den) if den != 0 else 1.0


def mel_ssim(ref: np.ndarray, deg: np.ndarray, sr: int = SAMPLE_RATE) -> float:
    fb = _mel_filterbank(sr, 2048)
    scores = []
    for ch in range(ref.shape[0]):
        ref_mel = np.log1p(fb @ (np.abs(_stft(ref[ch])) ** 2))
        deg_mel = np.log1p(fb @ (np.abs(_stft(deg[ch])) ** 2))
        frames = min(ref_mel.shape[-1], deg_mel.shape[-1])
        ref_mel, deg_mel = ref_mel[:, :frames], deg_mel[:, :frames]
        scale = max(float(ref_mel.max()), float(deg_mel.max()), 1e-8)
        ref_mel, deg_mel = ref_mel / scale, deg_mel / scale
        scores.extend(_ssim_1d(ref_mel[i], deg_mel[i]) for i in range(ref_mel.shape[0]))
    return float(np.mean(scores))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("degraded", type=Path)
    args = parser.parse_args()
    ref, deg, lag = align_pair(load_audio(args.reference), load_audio(args.degraded))
    print(f"Mel-SSIM: {mel_ssim(ref, deg):.4f} (aligned lag {lag} samples)")


if __name__ == "__main__":
    main()
