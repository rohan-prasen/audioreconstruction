"""Host-side Mid/Side STFT/iSTFT and continuous spectrogram overlap-add for v2."""

from __future__ import annotations

import math
from collections.abc import Callable

import torch
import torch.nn.functional as F

DEFAULT_SAMPLE_RATE = 44100
DEFAULT_N_FFT = 2048
DEFAULT_HOP_LENGTH = 512
DEFAULT_NUM_FRAMES = 256
DEFAULT_SEGMENT_LENGTH = (
    DEFAULT_NUM_FRAMES - 1
) * DEFAULT_HOP_LENGTH  # 130560 (~2.96s)
_INV_SQRT2 = 1.0 / math.sqrt(2.0)


def stereo_to_mid_side(waveform: torch.Tensor) -> torch.Tensor:
    """Unitary stereo (L, R) -> Mid/Side (M, S) along channel dimension -2."""
    if waveform.shape[-2] != 2:
        raise ValueError(f"Expected stereo channel dim == 2, got {waveform.shape[-2]}")
    left = waveform.select(-2, 0)
    right = waveform.select(-2, 1)
    mid = (left + right) * _INV_SQRT2
    side = (left - right) * _INV_SQRT2
    return torch.stack((mid, side), dim=-2)


def mid_side_to_stereo(ms_waveform: torch.Tensor) -> torch.Tensor:
    """Unitary Mid/Side (M, S) -> stereo (L, R) along channel dimension -2."""
    if ms_waveform.shape[-2] != 2:
        raise ValueError(f"Expected 2 M/S channels, got {ms_waveform.shape[-2]}")
    mid = ms_waveform.select(-2, 0)
    side = ms_waveform.select(-2, 1)
    left = (mid + side) * _INV_SQRT2
    right = (mid - side) * _INV_SQRT2
    return torch.stack((left, right), dim=-2)


def waveform_to_ms_spec(
    waveform: torch.Tensor,
    n_fft: int = DEFAULT_N_FFT,
    hop_length: int = DEFAULT_HOP_LENGTH,
) -> torch.Tensor:
    """Convert stereo waveform (B, 2, T) to raw Mid/Side complex STFT (B, 4, F, N_frames).

    Channel order is [M_re, M_im, S_re, S_im], always computed in float32.
    """
    if waveform.ndim != 3 or waveform.shape[1] != 2:
        raise ValueError(
            f"Expected waveform shape (B, 2, T), got {tuple(waveform.shape)}"
        )
    with torch.amp.autocast(waveform.device.type, enabled=False):
        b, _, t = waveform.shape
        ms = stereo_to_mid_side(waveform.float())
        window = torch.hann_window(
            n_fft, periodic=True, device=waveform.device, dtype=torch.float32
        )
        # Use zero padding if signal is shorter than n_fft // 2 + 1 to prevent reflect error
        pad_mode = "reflect" if t > n_fft // 2 else "constant"
        stft = torch.stft(
            ms.reshape(b * 2, t),
            n_fft=n_fft,
            hop_length=hop_length,
            win_length=n_fft,
            window=window,
            center=True,
            pad_mode=pad_mode,
            return_complex=True,
        )
        stft = stft.reshape(b, 2, stft.shape[-2], stft.shape[-1])
        m = stft[:, 0]
        s = stft[:, 1]
        return torch.stack((m.real, m.imag, s.real, s.imag), dim=1)


def ms_spec_to_waveform(
    spec: torch.Tensor,
    length: int,
    n_fft: int = DEFAULT_N_FFT,
    hop_length: int = DEFAULT_HOP_LENGTH,
) -> torch.Tensor:
    """Convert raw Mid/Side complex STFT (B, 4, F, N_frames) back to stereo (B, 2, length)."""
    if spec.ndim != 4 or spec.shape[1] != 4:
        raise ValueError(f"Expected spec shape (B, 4, F, N), got {tuple(spec.shape)}")
    with torch.amp.autocast(spec.device.type, enabled=False):
        spec_f = spec.float()
        b, _, f, n_frames = spec_f.shape
        m = torch.complex(spec_f[:, 0], spec_f[:, 1])
        s = torch.complex(spec_f[:, 2], spec_f[:, 3])
        ms_complex = torch.stack((m, s), dim=1).reshape(b * 2, f, n_frames)
        window = torch.hann_window(
            n_fft, periodic=True, device=spec.device, dtype=torch.float32
        )
        ms_wave = torch.istft(
            ms_complex,
            n_fft=n_fft,
            hop_length=hop_length,
            win_length=n_fft,
            window=window,
            center=True,
            length=length,
        )
        return mid_side_to_stereo(ms_wave.reshape(b, 2, length))


def track_peak_normalize(
    audio: torch.Tensor, eps: float = 1e-6
) -> tuple[torch.Tensor, float]:
    """Normalize an entire stereo track once by its global peak, preserving dynamic range."""
    peak = float(audio.abs().max().item())
    if peak <= eps:
        return audio.clone(), 0.0
    return audio / peak, peak


def overlap_add_spectrogram(
    spec: torch.Tensor,
    infer_fn: Callable[[torch.Tensor], torch.Tensor],
    *,
    window_frames: int = DEFAULT_NUM_FRAMES,
    hop_frames: int | None = None,
    batch_size: int = 8,
) -> torch.Tensor:
    """Run fixed-window inference over a full-song spectrogram (4, F, N) with exact Hann COLA.

    Pads both sides by hop_frames so every frame in [0, N) is covered by two overlapping
    windows whose periodic Hann weights sum identically to 1.0.
    """
    if spec.ndim != 3 or spec.shape[0] != 4:
        raise ValueError(f"Expected spec shape (4, F, N), got {tuple(spec.shape)}")
    if hop_frames is None:
        hop_frames = window_frames // 2
    if window_frames % 2 != 0 or hop_frames * 2 != window_frames:
        raise ValueError(
            "Exact 50% Hann COLA requires even window_frames and hop = window // 2"
        )

    total_frames = spec.shape[-1]
    pad_right = hop_frames + ((-total_frames) % hop_frames)
    padded = F.pad(spec, (hop_frames, pad_right))
    padded_frames = padded.shape[-1]

    starts = list(range(0, padded_frames - window_frames + 1, hop_frames))
    window = torch.hann_window(
        window_frames, periodic=True, device=spec.device, dtype=spec.dtype
    ).view(1, 1, window_frames)

    out = torch.zeros_like(padded)
    for idx in range(0, len(starts), max(1, batch_size)):
        batch_starts = starts[idx : idx + max(1, batch_size)]
        batch_in = torch.stack(
            [padded[:, :, s : s + window_frames] for s in batch_starts], dim=0
        )
        batch_out = infer_fn(batch_in)
        if batch_out.shape != batch_in.shape:
            raise ValueError(
                f"infer_fn returned shape {tuple(batch_out.shape)}, expected {tuple(batch_in.shape)}"
            )
        for s, item in zip(batch_starts, batch_out, strict=True):
            out[:, :, s : s + window_frames].addcmul_(item, window)

    return out[:, :, hop_frames : hop_frames + total_frames]
