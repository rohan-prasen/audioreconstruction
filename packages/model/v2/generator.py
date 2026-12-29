from __future__ import annotations

import torch
from torch import nn
from torch.utils.checkpoint import checkpoint

from model.v2.config import ModelV2Config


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

        self.head = nn.Conv1d(base, cfg.in_channels, kernel_size=7, padding=3)
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

        self.bitrate_scale = nn.Embedding(len(cfg.bitrates) + 1, cfg.in_channels)
        nn.init.ones_(self.bitrate_scale.weight)

        self.use_checkpointing = True

    def forward(
        self, x: torch.Tensor, bitrate_idx: torch.Tensor | None = None
    ) -> torch.Tensor:
        if bitrate_idx is None:
            bitrate_idx = torch.zeros(x.shape[0], dtype=torch.long, device=x.device)
        cond = self.conditioner(bitrate_idx)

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
        delta = self.head(x)

        diff = residual.shape[-1] - delta.shape[-1]
        if diff > 0:
            delta = nn.functional.pad(delta, (0, diff))
        elif diff < 0:
            delta = delta[:, :, : residual.shape[-1]]

        scale = self.bitrate_scale(bitrate_idx).unsqueeze(-1)
        return residual + delta * scale
