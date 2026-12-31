"""Band-Split Complex-STFT Dual-Path Conformer/RoFormer generator for Audio Reconstruction v2."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.checkpoint import checkpoint

from model.v2.stft import (
    DEFAULT_HOP_LENGTH,
    DEFAULT_N_FFT,
    DEFAULT_NUM_FRAMES,
    DEFAULT_SAMPLE_RATE,
    ms_spec_to_waveform,
    waveform_to_ms_spec,
)

# 47 perceptual frequency bands partitioning 1025 rFFT bins (0..22,050 Hz at 44.1 kHz, n_fft=2048):
#  0.00-1.03 kHz: 8 x 6   (48 bins, ~129 Hz/band)
#  1.03-4.13 kHz: 12 x 12 (144 bins, ~258 Hz/band)
#  4.13-8.27 kHz: 8 x 24  (192 bins, ~517 Hz/band)
#  8.27-14.47 kHz: 8 x 36 (288 bins, ~775 Hz/band)
# 14.47-16.54 kHz: 3 x 32 (96 bins, ~689 Hz/band — 128k transition)
# 16.54-19.29 kHz: 4 x 32 (128 bins, ~689 Hz/band — 128k-256k HF)
# 19.29-22.05 kHz: 3 x 32 + 33 (129 bins, ~689 Hz/band — 256k-320k air)
DEFAULT_BAND_WIDTHS: tuple[int, ...] = (
    (6,) * 8
    + (12,) * 12
    + (24,) * 8
    + (36,) * 8
    + (32,) * 3
    + (32,) * 4
    + (32, 32, 32, 33)
)


def band_slices_from_widths(widths: tuple[int, ...]) -> tuple[tuple[int, int], ...]:
    slices: list[tuple[int, int]] = []
    pos = 0
    for width in widths:
        if width <= 0:
            raise ValueError(f"Band width must be positive, got {width}")
        slices.append((pos, pos + width))
        pos += width
    return tuple(slices)


@dataclass(frozen=True)
class BandSplitConformerConfig:
    version: str = "v2-conformer"
    sample_rate: int = DEFAULT_SAMPLE_RATE
    n_fft: int = DEFAULT_N_FFT
    hop_length: int = DEFAULT_HOP_LENGTH
    num_frames: int = DEFAULT_NUM_FRAMES
    in_channels: int = 2
    dim: int = 192
    depth: int = 8
    heads: int = 6
    ffn_mult: int = 2
    conv_kernel_size: int = 7
    compression_eps: float = 1e-6
    band_widths: tuple[int, ...] = DEFAULT_BAND_WIDTHS
    frame_gate_power: float = 0.0
    side_gate_ratio: float = 0.0

    def __post_init__(self) -> None:
        if sum(self.band_widths) != self.n_freqs:
            raise ValueError(
                f"sum(band_widths)={sum(self.band_widths)} != n_freqs={self.n_freqs}"
            )
        if self.dim % self.heads != 0:
            raise ValueError(f"dim={self.dim} must be divisible by heads={self.heads}")
        if self.conv_kernel_size % 2 == 0:
            raise ValueError("conv_kernel_size must be odd for symmetric padding")

    @property
    def n_freqs(self) -> int:
        return self.n_fft // 2 + 1

    @property
    def segment_length(self) -> int:
        return (self.num_frames - 1) * self.hop_length

    @property
    def n_bands(self) -> int:
        return len(self.band_widths)

    def save(self, path: Path) -> None:
        data = asdict(self)
        data["band_widths"] = list(data["band_widths"])
        path.write_text(json.dumps(data, indent=2))

    @classmethod
    def load(cls, path: Path) -> BandSplitConformerConfig:
        data = json.loads(path.read_text())
        data["band_widths"] = tuple(data["band_widths"])
        return cls(**data)


def compress_ms_spec(spec: torch.Tensor, eps: float = 1e-6) -> torch.Tensor:
    """Exact bijective p=0.5 complex compression on (B, 4, F, T) [M_re, M_im, S_re, S_im].

    Uses pure elementwise Sqrt/Mul/Add/Div so ONNX opset 18 / CoreML / DirectML export cleanly.
    """
    with torch.amp.autocast(spec.device.type, enabled=False):
        s = spec.float()
        eps2 = eps * eps
        m_re, m_im, s_re, s_im = s[:, 0:1], s[:, 1:2], s[:, 2:3], s[:, 3:4]
        r_m = torch.sqrt(m_re * m_re + m_im * m_im + eps2)
        r_s = torch.sqrt(s_re * s_re + s_im * s_im + eps2)
        scale_m = torch.rsqrt(r_m + eps)
        scale_s = torch.rsqrt(r_s + eps)
        out = torch.cat(
            (m_re * scale_m, m_im * scale_m, s_re * scale_s, s_im * scale_s), dim=1
        )
    return out


def decompress_ms_spec(comp: torch.Tensor, eps: float = 1e-6) -> torch.Tensor:
    """Exact inverse of compress_ms_spec on (B, 4, F, T).

    Solves u = r / sqrt(r + eps) -> r = 0.5 * (u^2 + sqrt(u^4 + 4*u^2*eps)), then multiplies
    by sqrt(r + eps). Preserves exact identity at zero and bounded derivatives everywhere.
    """
    with torch.amp.autocast(comp.device.type, enabled=False):
        c = comp.float()
        eps2 = eps * eps
        m_re, m_im, s_re, s_im = c[:, 0:1], c[:, 1:2], c[:, 2:3], c[:, 3:4]
        u_m2 = m_re * m_re + m_im * m_im
        u_s2 = s_re * s_re + s_im * s_im
        r_m = 0.5 * (u_m2 + torch.sqrt(u_m2 * u_m2 + 4.0 * u_m2 * eps + eps2))
        r_s = 0.5 * (u_s2 + torch.sqrt(u_s2 * u_s2 + 4.0 * u_s2 * eps + eps2))
        inv_m = torch.sqrt(r_m + eps)
        inv_s = torch.sqrt(r_s + eps)
        out = torch.cat((m_re * inv_m, m_im * inv_m, s_re * inv_s, s_im * inv_s), dim=1)
    return out


class ExplicitMHSA(nn.Module):
    """Pure Linear + MatMul + Softmax multi-head self-attention for clean ONNX/CoreML export."""

    def __init__(self, dim: int, heads: int) -> None:
        super().__init__()
        self.dim = dim
        self.heads = heads
        self.head_dim = dim // heads
        self.scale = 1.0 / math.sqrt(self.head_dim)
        self.qkv = nn.Linear(dim, dim * 3)
        self.proj = nn.Linear(dim, dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (N, L, D)
        n, seq_len, _ = x.shape
        qkv = self.qkv(x).reshape(n, seq_len, 3, self.heads, self.head_dim)
        qkv = qkv.permute(2, 0, 3, 1, 4)
        q, k, v = qkv[0], qkv[1], qkv[2]
        attn = torch.matmul(q, k.transpose(-2, -1)) * self.scale
        attn = torch.softmax(attn, dim=-1)
        out = torch.matmul(attn, v)
        out = out.transpose(1, 2).reshape(n, seq_len, self.dim)
        return self.proj(out)


class TimeConvModule(nn.Module):
    """Conformer-style depthwise temporal convolution for sharp transients and pre-echo removal."""

    def __init__(self, dim: int, kernel_size: int = 7) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(dim)
        self.pw1 = nn.Linear(dim, dim * 2)
        self.dwconv = nn.Conv1d(
            dim,
            dim,
            kernel_size=kernel_size,
            padding=kernel_size // 2,
            groups=dim,
        )
        self.dw_norm = nn.GroupNorm(1, dim)
        self.act = nn.SiLU()
        self.pw2 = nn.Linear(dim, dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (N, T, D)
        h = self.pw1(self.norm(x))
        a, b = h.chunk(2, dim=-1)
        h = a * torch.sigmoid(b)
        h = self.act(self.dw_norm(self.dwconv(h.transpose(1, 2)))).transpose(1, 2)
        return self.pw2(h)


class FeedForward(nn.Module):
    def __init__(self, dim: int, mult: int = 2) -> None:
        super().__init__()
        hidden = dim * mult
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Linear(dim, hidden),
            nn.SiLU(),
            nn.Linear(hidden, dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class DualPathConformerBlock(nn.Module):
    """Alternates time-axis Conformer (DWConv + MHSA + FFN) and band-axis MHSA + FFN."""

    def __init__(
        self,
        dim: int,
        heads: int,
        ffn_mult: int = 2,
        conv_kernel_size: int = 7,
    ) -> None:
        super().__init__()
        self.time_conv = TimeConvModule(dim, kernel_size=conv_kernel_size)
        self.norm_t = nn.LayerNorm(dim)
        self.attn_t = ExplicitMHSA(dim, heads)
        self.ffn_t = FeedForward(dim, mult=ffn_mult)

        self.norm_f = nn.LayerNorm(dim)
        self.attn_f = ExplicitMHSA(dim, heads)
        self.ffn_f = FeedForward(dim, mult=ffn_mult)

    def forward(self, h: torch.Tensor) -> torch.Tensor:
        # h: (B, K, T, D)
        b, k, t, d = h.shape
        # 1. Time axis: (B*K, T, D)
        ht = h.reshape(b * k, t, d)
        ht = ht + self.time_conv(ht)
        ht = ht + self.attn_t(self.norm_t(ht))
        ht = ht + self.ffn_t(ht)
        h = ht.reshape(b, k, t, d)

        # 2. Band axis: (B*T, K, D)
        hf = h.permute(0, 2, 1, 3).reshape(b * t, k, d)
        hf = hf + self.attn_f(self.norm_f(hf))
        hf = hf + self.ffn_f(hf)
        return hf.reshape(b, t, k, d).permute(0, 2, 1, 3)


class BandEncoder(nn.Module):
    """Scale-aware perceptual band encoder concatenating normalized bins with Mid/Side log-RMS."""

    def __init__(self, width: int, dim: int) -> None:
        super().__init__()
        feat_dim = 4 * width
        self.norm = nn.LayerNorm(feat_dim)
        self.proj = nn.Linear(feat_dim + 2, dim)

    def forward(self, sub: torch.Tensor) -> torch.Tensor:
        # sub: (B, 4, W, T) -> Mid=[0:2], Side=[2:4]
        b, _, w, t = sub.shape
        # Explicit Mid/Side log-RMS energy per frame in float32 (safe under T4 fp16 autocast)
        with torch.amp.autocast(sub.device.type, enabled=False):
            sub_f = sub.float()
            mid_rms = torch.log(sub_f[:, 0:2].square().mean(dim=(1, 2)) + 1e-6) * (
                1.0 / math.log(10.0)
            )
            side_rms = torch.log(sub_f[:, 2:4].square().mean(dim=(1, 2)) + 1e-6) * (
                1.0 / math.log(10.0)
            )
        flat = sub.permute(0, 3, 1, 2).reshape(b, t, 4 * w)
        normed = self.norm(flat)
        energy = torch.stack((mid_rms, side_rms), dim=-1).to(dtype=normed.dtype)
        return self.proj(torch.cat((normed, energy), dim=-1))


class BandDecoder(nn.Module):
    """Zero-initialized gated residual projection back to complex Mid/Side bins."""

    def __init__(self, width: int, dim: int) -> None:
        super().__init__()
        self.width = width
        self.mlp = nn.Sequential(
            nn.Linear(dim, dim * 2),
            nn.SiLU(),
            nn.Linear(dim * 2, 4 * width),
        )
        self.gate = nn.Linear(dim, 1)
        nn.init.zeros_(self.mlp[-1].weight)
        nn.init.zeros_(self.mlp[-1].bias)
        nn.init.zeros_(self.gate.weight)
        nn.init.constant_(self.gate.bias, -2.0)

    def forward(self, h: torch.Tensor) -> torch.Tensor:
        # h: (B, T, D) -> (B, 4, W, T)
        b, t, _ = h.shape
        delta = self.mlp(h) * torch.sigmoid(self.gate(h))
        return delta.reshape(b, t, 4, self.width).permute(0, 2, 3, 1)


class BandSplitConformerGenerator(nn.Module):
    """ONNX-native Band-Split Complex-STFT Dual-Path Conformer/RoFormer generator.

    Input/output contract: raw Mid/Side complex STFT tensor of shape (B, 4, n_freqs, num_frames).
    """

    def __init__(self, cfg: BandSplitConformerConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.band_slices = band_slices_from_widths(cfg.band_widths)
        self.encoders = nn.ModuleList(BandEncoder(w, cfg.dim) for w in cfg.band_widths)
        self.band_pos = nn.Parameter(torch.randn(1, cfg.n_bands, 1, cfg.dim) * 0.02)
        self.time_pos = nn.Parameter(torch.randn(1, 1, cfg.num_frames, cfg.dim) * 0.02)
        self.blocks = nn.ModuleList(
            DualPathConformerBlock(
                dim=cfg.dim,
                heads=cfg.heads,
                ffn_mult=cfg.ffn_mult,
                conv_kernel_size=cfg.conv_kernel_size,
            )
            for _ in range(cfg.depth)
        )
        self.final_norm = nn.LayerNorm(cfg.dim)
        self.decoders = nn.ModuleList(BandDecoder(w, cfg.dim) for w in cfg.band_widths)
        self.use_checkpointing = False

    def forward(self, spec: torch.Tensor) -> torch.Tensor:
        # spec: (B, 4, F, T) raw Mid/Side complex STFT
        comp_in = compress_ms_spec(spec, eps=self.cfg.compression_eps)
        comp_work = comp_in.to(dtype=self.band_pos.dtype)
        t = comp_work.shape[-1]

        band_tokens = [
            enc(comp_work[:, :, start:end, :])
            for enc, (start, end) in zip(self.encoders, self.band_slices, strict=True)
        ]
        h = torch.stack(band_tokens, dim=1) + self.band_pos + self.time_pos[:, :, :t, :]

        for block in self.blocks:
            if self.use_checkpointing and self.training:
                h = checkpoint(block, h, use_reentrant=False)
            else:
                h = block(h)

        h = self.final_norm(h)
        deltas = [dec(h[:, idx, :, :]) for idx, dec in enumerate(self.decoders)]
        delta_comp = torch.cat(deltas, dim=2).float()
        if self.cfg.frame_gate_power > 0.0 or self.cfg.side_gate_ratio > 0.0:
            with torch.amp.autocast(spec.device.type, enabled=False):
                s_f = spec.float()
                if self.cfg.frame_gate_power > 0.0:
                    frame_pwr = s_f.square().mean(dim=(1, 2), keepdim=True)
                    frame_gate = frame_pwr / (frame_pwr + self.cfg.frame_gate_power)
                    delta_comp = delta_comp * frame_gate
                if self.cfg.side_gate_ratio > 0.0:
                    mid_pwr = s_f[:, 0:2].square().mean(dim=(1, 2, 3), keepdim=True)
                    side_pwr = s_f[:, 2:4].square().mean(dim=(1, 2, 3), keepdim=True)
                    side_ratio = side_pwr / (mid_pwr + 1e-12)
                    side_gate = side_ratio / (side_ratio + self.cfg.side_gate_ratio)
                    delta_comp = torch.cat(
                        (delta_comp[:, 0:2], delta_comp[:, 2:4] * side_gate), dim=1
                    )
        comp_out = comp_in + delta_comp
        return decompress_ms_spec(comp_out, eps=self.cfg.compression_eps)

    def forward_waveform(self, waveform: torch.Tensor) -> torch.Tensor:
        """Convenience PyTorch wrapper: stereo waveform (B, 2, T) -> stereo waveform (B, 2, T)."""
        spec = waveform_to_ms_spec(
            waveform, n_fft=self.cfg.n_fft, hop_length=self.cfg.hop_length
        )
        spec_out = self(spec)
        return ms_spec_to_waveform(
            spec_out,
            length=waveform.shape[-1],
            n_fft=self.cfg.n_fft,
            hop_length=self.cfg.hop_length,
        )


def export_v2_onnx(
    generator: BandSplitConformerGenerator,
    output_dir: Path,
    *,
    opset: int = 18,
    verify: bool = True,
    verify_batches: tuple[int, ...] = (1, 3, 8),
    atol: float = 1e-4,
) -> Path:
    """Export BandSplitConformerGenerator to dynamic-batch ONNX and verify ORT CPU parity."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cfg = generator.cfg
    model_cpu = generator.eval().to("cpu")
    model_cpu.use_checkpointing = False
    dummy = torch.randn(1, 4, cfg.n_freqs, cfg.num_frames, dtype=torch.float32)

    onnx_path = output_dir / "model.onnx"
    torch.onnx.export(
        model_cpu,
        dummy,
        str(onnx_path),
        input_names=["spec"],
        output_names=["spec_out"],
        dynamic_axes={"spec": {0: "batch"}, "spec_out": {0: "batch"}},
        opset_version=opset,
        dynamo=False,
    )
    cfg.save(output_dir / "config.json")

    if verify:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = min(4, max(1, torch.get_num_threads()))
        session = ort.InferenceSession(
            str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        for batch_size in verify_batches:
            sample = torch.randn(
                batch_size, 4, cfg.n_freqs, cfg.num_frames, dtype=torch.float32
            )
            with torch.inference_mode():
                expected = model_cpu(sample).numpy()
            actual = session.run(["spec_out"], {"spec": sample.numpy()})[0]
            if actual.shape != expected.shape:
                raise RuntimeError(
                    f"ONNX batch {batch_size}: expected {expected.shape}, got {actual.shape}"
                )
            max_diff = float(np.abs(expected - actual).max())
            if max_diff >= atol:
                raise RuntimeError(
                    f"ONNX batch {batch_size}: max abs diff {max_diff:.6g} >= {atol}"
                )
    return onnx_path
