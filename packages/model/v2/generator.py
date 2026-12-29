from __future__ import annotations

import torch
from torch import nn
from torch.utils.checkpoint import checkpoint

from model.v2.config import ModelV2Config


@torch.no_grad()
def detect_cutoff_hz(
    x: torch.Tensor,
    sample_rate: int = 44100,
    min_cutoff_hz: float = 15500.0,
    max_cutoff_hz: float = 20500.0,
    drop_db: float = 30.0,
    knee_offset_hz: float = 400.0,
) -> torch.Tensor:
    """Estimate each stereo clip's MP3 lowpass cutoff directly from its spectrum."""
    with torch.amp.autocast(x.device.type, enabled=False):
        b, c, t = x.shape
        n_fft = min(2048, t)
        hop = max(1, n_fft // 4)
        window = torch.hann_window(n_fft, device=x.device, dtype=torch.float32)
        mag = torch.stft(
            x.float().reshape(b * c, t),
            n_fft=n_fft,
            hop_length=hop,
            window=window,
            return_complex=True,
        ).abs()
        psd = (mag * mag).reshape(b, c, mag.shape[-2], -1).mean(dim=(1, 3))
        psd_db = 10.0 * torch.log10(psd + 1e-12)
        freqs = torch.fft.rfftfreq(
            n_fft, d=1.0 / sample_rate, device=x.device, dtype=torch.float32
        )
        ref_mask = (freqs >= 10000.0) & (freqs <= 14000.0)
        if not ref_mask.any():
            return torch.full((b,), min_cutoff_hz, device=x.device, dtype=torch.float32)
        ref_db = psd_db[:, ref_mask].mean(dim=-1, keepdim=True)
        cand_mask = (freqs >= 14500.0) & (freqs <= 21000.0)
        above = (psd_db >= (ref_db - drop_db)) & cand_mask.unsqueeze(0)
        cand_freqs = torch.where(
            above, freqs.unsqueeze(0), torch.full_like(psd_db, min_cutoff_hz)
        )
        cutoff = cand_freqs.max(dim=-1).values - knee_offset_hz
        return cutoff.clamp(min_cutoff_hz, max_cutoff_hz)


def combine_band_residuals(
    inband: torch.Tensor,
    hf: torch.Tensor,
    cutoff_hz: torch.Tensor,
    sample_rate: int = 44100,
    trans_hz: float = 500.0,
) -> torch.Tensor:
    """Merge low-passed in-band residual and high-passed HF residual via complementary crossover."""
    with torch.amp.autocast(inband.device.type, enabled=False):
        n = inband.shape[-1]
        freqs = torch.fft.rfftfreq(
            n, d=1.0 / sample_rate, device=inband.device, dtype=torch.float32
        ).view(1, 1, -1)
        cut = cutoff_hz.float().to(inband.device).view(-1, 1, 1)
        ramp = ((freqs - (cut - trans_hz)) / max(trans_hz, 1.0)).clamp(0.0, 1.0)
        hf_mask = 0.5 - 0.5 * torch.cos(torch.pi * ramp)
        lo_mask = 1.0 - hf_mask
        spec_lo = torch.fft.rfft(inband.float(), dim=-1) * lo_mask
        spec_hi = torch.fft.rfft(hf.float(), dim=-1) * hf_mask
        merged = torch.fft.irfft(spec_lo + spec_hi, n=n, dim=-1)
    return merged.to(dtype=inband.dtype)


def _group_norm(channels: int, max_groups: int) -> nn.GroupNorm:
    groups = min(max_groups, channels)
    while groups > 1 and channels % groups != 0:
        groups -= 1
    return nn.GroupNorm(groups, channels)


class BitrateConditioner(nn.Module):
    """Maps bitrate index (0 = unknown, 1..N = known bitrates) to an embedding."""

    def __init__(self, num_bitrates: int, cond_dim: int) -> None:
        super().__init__()
        self.embedding = nn.Embedding(num_bitrates + 1, cond_dim)
        self.mlp = nn.Sequential(
            nn.Linear(cond_dim, cond_dim),
            nn.SiLU(),
            nn.Linear(cond_dim, cond_dim),
        )

    def forward(self, bitrate_idx: torch.Tensor) -> torch.Tensor:
        return self.mlp(self.embedding(bitrate_idx))


class FiLM(nn.Module):
    """Feature-wise linear modulation initialized to identity."""

    def __init__(self, cond_dim: int, channels: int) -> None:
        super().__init__()
        self.proj = nn.Linear(cond_dim, channels * 2)
        nn.init.zeros_(self.proj.weight)
        nn.init.zeros_(self.proj.bias)

    def forward(self, x: torch.Tensor, cond: torch.Tensor) -> torch.Tensor:
        scale, shift = self.proj(cond).chunk(2, dim=-1)
        return x * (1.0 + scale.unsqueeze(-1)) + shift.unsqueeze(-1)


class ConvBlockV2(nn.Module):
    def __init__(
        self,
        in_ch: int,
        out_ch: int,
        kernel_size: int,
        norm_groups: int,
        dilation: int = 1,
        cond_dim: int | None = None,
    ) -> None:
        super().__init__()
        padding = (kernel_size * dilation - dilation) // 2
        self.conv = nn.Conv1d(
            in_ch, out_ch, kernel_size, padding=padding, dilation=dilation
        )
        self.norm = _group_norm(out_ch, norm_groups)
        self.film = FiLM(cond_dim, out_ch) if cond_dim is not None else None
        self.act = nn.LeakyReLU(0.2)

    def forward(
        self, x: torch.Tensor, cond: torch.Tensor | None = None
    ) -> torch.Tensor:
        h = self.norm(self.conv(x))
        if self.film is not None and cond is not None:
            h = self.film(h, cond)
        return self.act(h)


class EncoderBlockV2(nn.Module):
    def __init__(
        self, in_ch: int, out_ch: int, kernel_size: int, norm_groups: int
    ) -> None:
        super().__init__()
        self.conv1 = ConvBlockV2(in_ch, out_ch, kernel_size, norm_groups)
        self.conv2 = ConvBlockV2(out_ch, out_ch, kernel_size, norm_groups)
        self.downsample = nn.Conv1d(out_ch, out_ch, kernel_size=4, stride=2, padding=1)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        skip = self.conv2(self.conv1(x))
        return self.downsample(skip), skip


class DecoderBlockV2(nn.Module):
    def __init__(
        self,
        in_ch: int,
        skip_ch: int,
        out_ch: int,
        kernel_size: int,
        norm_groups: int,
        cond_dim: int,
    ) -> None:
        super().__init__()
        self.upsample = nn.ConvTranspose1d(
            in_ch, in_ch, kernel_size=4, stride=2, padding=1
        )
        self.conv1 = ConvBlockV2(
            in_ch + skip_ch, out_ch, kernel_size, norm_groups, cond_dim=cond_dim
        )
        self.conv2 = ConvBlockV2(out_ch, out_ch, kernel_size, norm_groups)

    def forward(
        self, x: torch.Tensor, skip: torch.Tensor, cond: torch.Tensor
    ) -> torch.Tensor:
        x = self.upsample(x)
        diff = skip.shape[-1] - x.shape[-1]
        if diff > 0:
            x = nn.functional.pad(x, (0, diff))
        elif diff < 0:
            skip = nn.functional.pad(skip, (0, -diff))
        x = torch.cat([x, skip], dim=1)
        return self.conv2(self.conv1(x, cond))


class BottleneckV2(nn.Module):
    def __init__(
        self,
        channels: int,
        kernel_size: int,
        dilations: tuple[int, ...],
        norm_groups: int,
        cond_dim: int,
    ) -> None:
        super().__init__()
        self.layers = nn.ModuleList(
            ConvBlockV2(
                channels,
                channels,
                kernel_size,
                norm_groups,
                dilation=d,
                cond_dim=cond_dim,
            )
            for d in dilations
        )

    def forward(self, x: torch.Tensor, cond: torch.Tensor) -> torch.Tensor:
        for layer in self.layers:
            x = x + layer(x, cond)
        return x


class GeneratorV2(nn.Module):
    """Bitrate-conditioned 1D U-Net with GroupNorm and zero-initialized residual head."""

    def __init__(self, cfg: ModelV2Config) -> None:
        super().__init__()
        self.cfg = cfg
        mults = cfg.channel_multipliers
        base = cfg.base_channels
        channels = [cfg.in_channels] + [base * m for m in mults]

        self.conditioner = BitrateConditioner(len(cfg.bitrates), cfg.cond_dim)
        self.encoders = nn.ModuleList(
            EncoderBlockV2(
                channels[i], channels[i + 1], cfg.kernel_size, cfg.norm_groups
            )
            for i in range(len(mults))
        )
        self.bottleneck = BottleneckV2(
            channels[-1],
            cfg.kernel_size,
            cfg.bottleneck_dilations,
            cfg.norm_groups,
            cfg.cond_dim,
        )

        dec_channels = list(reversed(channels[1:]))
        self.decoders = nn.ModuleList(
            DecoderBlockV2(
                dec_channels[i],
                dec_channels[i],
                dec_channels[i + 1],
                cfg.decoder_kernel_size,
                cfg.norm_groups,
                cfg.cond_dim,
            )
            for i in range(len(mults) - 1)
        )
        self.final_decoder = DecoderBlockV2(
            dec_channels[-1],
            dec_channels[-1],
            base,
            cfg.decoder_kernel_size,
            cfg.norm_groups,
            cfg.cond_dim,
        )

        self.inband_head = nn.Conv1d(base, cfg.in_channels, kernel_size=7, padding=3)
        nn.init.zeros_(self.inband_head.weight)
        nn.init.zeros_(self.inband_head.bias)

        self.hf_head = nn.Conv1d(base, cfg.in_channels, kernel_size=7, padding=3)
        nn.init.zeros_(self.hf_head.weight)
        nn.init.zeros_(self.hf_head.bias)

        self.bitrate_inband_scale = nn.Embedding(len(cfg.bitrates) + 1, cfg.in_channels)
        nn.init.ones_(self.bitrate_inband_scale.weight)
        self.bitrate_hf_scale = nn.Embedding(len(cfg.bitrates) + 1, cfg.in_channels)
        nn.init.ones_(self.bitrate_hf_scale.weight)

        self.use_checkpointing = True

    def forward(
        self, x: torch.Tensor, bitrate_idx: torch.Tensor | None = None
    ) -> torch.Tensor:
        if bitrate_idx is None:
            bitrate_idx = torch.zeros(x.shape[0], dtype=torch.long, device=x.device)
        cond = self.conditioner(bitrate_idx)
        cutoff_hz = detect_cutoff_hz(x, sample_rate=self.cfg.sample_rate)

        residual = x
        skips: list[torch.Tensor] = []
        for encoder in self.encoders:
            if self.use_checkpointing and self.training:
                x, skip = checkpoint(encoder, x, use_reentrant=False)
            else:
                x, skip = encoder(x)
            skips.append(skip)

        x = self.bottleneck(x, cond)

        skips = list(reversed(skips))
        for i, decoder in enumerate(self.decoders):
            x = decoder(x, skips[i], cond)
        x = self.final_decoder(x, skips[-1], cond)

        inband_delta = self.inband_head(x) * self.bitrate_inband_scale(
            bitrate_idx
        ).unsqueeze(-1)
        hf_delta = self.hf_head(x) * self.bitrate_hf_scale(bitrate_idx).unsqueeze(-1)

        diff = residual.shape[-1] - inband_delta.shape[-1]
        if diff > 0:
            inband_delta = nn.functional.pad(inband_delta, (0, diff))
            hf_delta = nn.functional.pad(hf_delta, (0, diff))
        elif diff < 0:
            inband_delta = inband_delta[:, :, : residual.shape[-1]]
            hf_delta = hf_delta[:, :, : residual.shape[-1]]

        delta = combine_band_residuals(
            inband_delta, hf_delta, cutoff_hz, sample_rate=self.cfg.sample_rate
        )
        return residual + delta
