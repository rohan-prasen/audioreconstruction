"""WeightNorm Multi-Resolution STFT Discriminator (MRD) for v2 Stage 2 fine-tuning."""

from __future__ import annotations

import torch
from torch import nn
from torch.nn.utils.parametrizations import weight_norm


class ResolutionDiscriminator(nn.Module):
    """2D spectrogram discriminator at a single STFT resolution with WeightNorm."""

    def __init__(
        self,
        n_fft: int,
        hop_length: int,
        in_channels: int = 2,
        channels: int = 32,
    ) -> None:
        super().__init__()
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.convs = nn.ModuleList(
            [
                weight_norm(nn.Conv2d(in_channels, channels, (3, 9), padding=(1, 4))),
                weight_norm(
                    nn.Conv2d(channels, channels, (3, 9), stride=(1, 2), padding=(1, 4))
                ),
                weight_norm(
                    nn.Conv2d(channels, channels, (3, 9), stride=(1, 2), padding=(1, 4))
                ),
                weight_norm(
                    nn.Conv2d(channels, channels, (3, 9), stride=(1, 2), padding=(1, 4))
                ),
                weight_norm(nn.Conv2d(channels, channels, (3, 3), padding=(1, 1))),
            ]
        )
        self.head = weight_norm(nn.Conv2d(channels, 1, (3, 3), padding=(1, 1)))
        self.act = nn.LeakyReLU(0.2)

    def _spectrogram(self, x: torch.Tensor) -> torch.Tensor:
        with torch.amp.autocast(x.device.type, enabled=False):
            b, c, t = x.shape
            window = torch.hann_window(self.n_fft, device=x.device, dtype=torch.float32)
            mag = torch.stft(
                x.float().reshape(b * c, t),
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                window=window,
                return_complex=True,
            ).abs()
            # (B, C, F, T_frames) in log1p-compressed magnitude space
            return torch.log1p(mag).reshape(b, c, mag.shape[-2], mag.shape[-1])

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, list[torch.Tensor]]:
        spec = self._spectrogram(x).to(dtype=x.dtype)
        features: list[torch.Tensor] = []
        h = spec
        for conv in self.convs:
            h = self.act(conv(h))
            features.append(h)
        logit = self.head(h)
        return logit, features


class MultiResolutionDiscriminator(nn.Module):
    """Multi-resolution 2D STFT discriminator (no BatchNorm, sees up to 22 kHz)."""

    def __init__(
        self,
        in_channels: int = 2,
        fft_sizes: tuple[int, ...] = (512, 1024, 2048),
    ) -> None:
        super().__init__()
        self.discriminators = nn.ModuleList(
            ResolutionDiscriminator(
                n_fft=n_fft,
                hop_length=n_fft // 4,
                in_channels=in_channels,
            )
            for n_fft in fft_sizes
        )

    def forward(
        self, x: torch.Tensor
    ) -> tuple[list[torch.Tensor], list[list[torch.Tensor]]]:
        logits: list[torch.Tensor] = []
        all_features: list[list[torch.Tensor]] = []
        for disc in self.discriminators:
            logit, feats = disc(x)
            logits.append(logit)
            all_features.append(feats)
        return logits, all_features
