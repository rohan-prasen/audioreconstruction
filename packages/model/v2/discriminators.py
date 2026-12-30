"""Composite WeightNorm Multi-Band Complex STFT + Multi-Period Discriminator for v2 Stage 2."""

from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn
from torch.nn.utils.parametrizations import weight_norm

from model.v2.stft import stereo_to_mid_side

# Dedicated sub-bands (Hz) so 12-16k, 16-19k, and 19-22.05k each get dedicated discriminator capacity
DEFAULT_SUBBANDS_HZ: tuple[tuple[float, float], ...] = (
    (0.0, 4000.0),
    (4000.0, 8000.0),
    (8000.0, 12000.0),
    (12000.0, 16000.0),
    (16000.0, 19000.0),
    (19000.0, 22050.0),
)

HF_FOCUSED_SUBBAND_WEIGHTS: tuple[float, ...] = (1.0, 1.0, 1.0, 1.25, 2.0, 2.0)


class SubBand2DCNN(nn.Module):
    """Lightweight WeightNorm 2D CNN over one frequency sub-band of [Re, Im, log(|X|+1e-5)]."""

    def __init__(self, in_channels: int = 12, channels: int = 32) -> None:
        super().__init__()
        self.convs = nn.ModuleList(
            [
                weight_norm(
                    nn.Conv2d(in_channels, channels, kernel_size=(3, 9), padding=(1, 4))
                ),
                weight_norm(
                    nn.Conv2d(
                        channels,
                        channels,
                        kernel_size=(3, 9),
                        stride=(1, 2),
                        padding=(1, 4),
                    )
                ),
                weight_norm(
                    nn.Conv2d(
                        channels,
                        channels,
                        kernel_size=(3, 9),
                        stride=(2, 2),
                        padding=(1, 4),
                    )
                ),
                weight_norm(
                    nn.Conv2d(
                        channels,
                        channels,
                        kernel_size=(3, 9),
                        stride=(2, 2),
                        padding=(1, 4),
                    )
                ),
                weight_norm(
                    nn.Conv2d(channels, channels, kernel_size=(3, 3), padding=(1, 1))
                ),
            ]
        )
        self.head = weight_norm(
            nn.Conv2d(channels, 1, kernel_size=(3, 3), padding=(1, 1))
        )
        self.act = nn.LeakyReLU(0.2)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, list[torch.Tensor]]:
        features: list[torch.Tensor] = []
        h = x
        for conv in self.convs:
            h = self.act(conv(h))
            features.append(h)
        logit = self.head(h)
        return logit, features


class SingleResolutionMultiBandSTFTD(nn.Module):
    """Computes complex + true-log STFT over (L, R, M, S) and routes each sub-band to its own CNN."""

    def __init__(
        self,
        n_fft: int,
        hop_length: int,
        sample_rate: int = 44100,
        subbands_hz: tuple[tuple[float, float], ...] = DEFAULT_SUBBANDS_HZ,
        channels: int = 32,
    ) -> None:
        super().__init__()
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.sample_rate = sample_rate
        n_freqs = n_fft // 2 + 1
        hz_per_bin = sample_rate / float(n_fft)

        slices: list[tuple[int, int]] = []
        for low_hz, high_hz in subbands_hz:
            lo = max(0, round(low_hz / hz_per_bin))
            hi = min(n_freqs, max(lo + 4, round(high_hz / hz_per_bin)))
            if hi > n_freqs:
                hi = n_freqs
                lo = max(0, hi - 4)
            slices.append((lo, hi))
        self.band_slices = tuple(slices)
        # 4 audio views (L, R, M, S) x 3 features (real, imag, log(mag + 1e-5)) = 12 channels
        self.band_nets = nn.ModuleList(
            SubBand2DCNN(in_channels=12, channels=channels) for _ in self.band_slices
        )

    def _compute_features(self, x: torch.Tensor) -> torch.Tensor:
        with torch.amp.autocast(x.device.type, enabled=False):
            b, _, t = x.shape
            ms = stereo_to_mid_side(x.float())
            views = torch.cat((x.float(), ms), dim=1)  # (B, 4, T)
            window = torch.hann_window(
                self.n_fft, periodic=True, device=x.device, dtype=torch.float32
            )
            pad_mode = "reflect" if t > self.n_fft // 2 else "constant"
            stft = torch.stft(
                views.reshape(b * 4, t),
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                win_length=self.n_fft,
                window=window,
                center=True,
                pad_mode=pad_mode,
                return_complex=True,
            )
            stft = stft.reshape(b, 4, stft.shape[-2], stft.shape[-1])
            mag = stft.abs()
            # True log magnitude (NOT log1p!) scaled to O(1) so 16-22 kHz has full gradient visibility
            log_mag = torch.log(mag + 1e-5) / 5.0
            # Lightly compressed real/imag so HF complex phase is visible alongside low-freq peaks
            inv_s = torch.rsqrt(mag + 1e-5)
            re_c = stft.real * inv_s
            im_c = stft.imag * inv_s
            return torch.cat((re_c, im_c, log_mag), dim=1)

    def forward(
        self, x: torch.Tensor
    ) -> tuple[list[torch.Tensor], list[list[torch.Tensor]]]:
        feat = self._compute_features(x).to(dtype=x.dtype)
        logits: list[torch.Tensor] = []
        all_features: list[list[torch.Tensor]] = []
        for net, (lo, hi) in zip(self.band_nets, self.band_slices, strict=True):
            logit, feats = net(feat[:, :, lo:hi, :])
            logits.append(logit)
            all_features.append(feats)
        return logits, all_features


class MultiBandSTFTDiscriminator(nn.Module):
    """DAC-style Multi-Band Multi-Scale Complex STFT Discriminator (no log1p, no BatchNorm)."""

    def __init__(
        self,
        fft_sizes: tuple[int, ...] = (512, 1024, 2048),
        sample_rate: int = 44100,
        subbands_hz: tuple[tuple[float, float], ...] = DEFAULT_SUBBANDS_HZ,
        channels: int = 32,
    ) -> None:
        super().__init__()
        self.resolutions = nn.ModuleList(
            SingleResolutionMultiBandSTFTD(
                n_fft=n_fft,
                hop_length=n_fft // 4,
                sample_rate=sample_rate,
                subbands_hz=subbands_hz,
                channels=channels,
            )
            for n_fft in fft_sizes
        )

    def forward(
        self, x: torch.Tensor
    ) -> tuple[list[torch.Tensor], list[list[torch.Tensor]]]:
        logits: list[torch.Tensor] = []
        features: list[list[torch.Tensor]] = []
        for res in self.resolutions:
            r_logits, r_feats = res(x)
            logits.extend(r_logits)
            features.extend(r_feats)
        return logits, features


class PeriodDiscriminator(nn.Module):
    """Single-period 2D WeightNorm discriminator for harmonic periodicity and transient crispness."""

    def __init__(
        self, period: int, in_channels: int = 2, base_channels: int = 32
    ) -> None:
        super().__init__()
        self.period = period
        c = base_channels
        self.convs = nn.ModuleList(
            [
                weight_norm(
                    nn.Conv2d(in_channels, c, (5, 1), stride=(3, 1), padding=(2, 0))
                ),
                weight_norm(nn.Conv2d(c, c * 2, (5, 1), stride=(3, 1), padding=(2, 0))),
                weight_norm(
                    nn.Conv2d(c * 2, c * 4, (5, 1), stride=(3, 1), padding=(2, 0))
                ),
                weight_norm(
                    nn.Conv2d(c * 4, c * 8, (5, 1), stride=(3, 1), padding=(2, 0))
                ),
                weight_norm(
                    nn.Conv2d(c * 8, c * 8, (5, 1), stride=(1, 1), padding=(2, 0))
                ),
            ]
        )
        self.head = weight_norm(nn.Conv2d(c * 8, 1, (3, 1), padding=(1, 0)))
        self.act = nn.LeakyReLU(0.2)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, list[torch.Tensor]]:
        b, c, t = x.shape
        rem = t % self.period
        if rem != 0:
            pad = self.period - rem
            mode = "reflect" if t > pad else "constant"
            x = F.pad(x, (0, pad), mode=mode)
            t = t + pad
        h = x.reshape(b, c, t // self.period, self.period)
        features: list[torch.Tensor] = []
        for conv in self.convs:
            h = self.act(conv(h))
            features.append(h)
        logit = self.head(h)
        return logit, features


class MultiPeriodDiscriminator(nn.Module):
    """HiFi-GAN / BigVGAN-style Multi-Period Discriminator with WeightNorm."""

    def __init__(
        self,
        periods: tuple[int, ...] = (2, 3, 5, 7, 11),
        in_channels: int = 2,
        base_channels: int = 32,
    ) -> None:
        super().__init__()
        self.discriminators = nn.ModuleList(
            PeriodDiscriminator(p, in_channels=in_channels, base_channels=base_channels)
            for p in periods
        )

    def forward(
        self, x: torch.Tensor
    ) -> tuple[list[torch.Tensor], list[list[torch.Tensor]]]:
        logits: list[torch.Tensor] = []
        features: list[list[torch.Tensor]] = []
        for disc in self.discriminators:
            logit, feats = disc(x)
            logits.append(logit)
            features.append(feats)
        return logits, features


class CompositeDiscriminator(nn.Module):
    """Combines Multi-Band Complex STFT Discriminator and Multi-Period Discriminator."""

    def __init__(
        self,
        *,
        sample_rate: int = 44100,
        fft_sizes: tuple[int, ...] = (512, 1024, 2048),
        periods: tuple[int, ...] = (2, 3, 5, 7, 11),
        stft_channels: int = 32,
        mpd_base_channels: int = 32,
    ) -> None:
        super().__init__()
        self.mb_stft = MultiBandSTFTDiscriminator(
            fft_sizes=fft_sizes,
            sample_rate=sample_rate,
            channels=stft_channels,
        )
        self.mpd = MultiPeriodDiscriminator(
            periods=periods,
            in_channels=2,
            base_channels=mpd_base_channels,
        )

    @property
    def hf_loss_weights(self) -> list[float]:
        """Sub-band weights giving 12-16k (1.25x) and 16-22k (2.0x) stronger GAN texture focus."""
        stft_w = list(HF_FOCUSED_SUBBAND_WEIGHTS) * len(self.mb_stft.resolutions)
        mpd_w = [1.0] * len(self.mpd.discriminators)
        return stft_w + mpd_w

    def forward(
        self, x: torch.Tensor
    ) -> tuple[list[torch.Tensor], list[list[torch.Tensor]]]:
        s_logits, s_feats = self.mb_stft(x)
        p_logits, p_feats = self.mpd(x)
        return s_logits + p_logits, s_feats + p_feats


def hinge_discriminator_loss(
    real_logits: list[torch.Tensor],
    fake_logits: list[torch.Tensor],
    *,
    weights: list[float] | None = None,
    sample_mask: torch.Tensor | None = None,
) -> torch.Tensor:
    if sample_mask is not None and not sample_mask.any():
        return real_logits[0].new_tensor(0.0)
    w_list = weights if weights is not None else [1.0] * len(real_logits)
    loss = real_logits[0].new_tensor(0.0)
    w_sum = 0.0
    for real_l, fake_l, w in zip(real_logits, fake_logits, w_list, strict=True):
        rl = real_l[sample_mask].float() if sample_mask is not None else real_l.float()
        fl = fake_l[sample_mask].float() if sample_mask is not None else fake_l.float()
        loss = loss + w * (F.relu(1.0 - rl).mean() + F.relu(1.0 + fl).mean())
        w_sum += w
    return loss / max(w_sum, 1e-8)


def hinge_generator_loss(
    fake_logits: list[torch.Tensor],
    *,
    weights: list[float] | None = None,
    sample_mask: torch.Tensor | None = None,
) -> torch.Tensor:
    if sample_mask is not None and not sample_mask.any():
        return fake_logits[0].new_tensor(0.0)
    w_list = weights if weights is not None else [1.0] * len(fake_logits)
    loss = fake_logits[0].new_tensor(0.0)
    w_sum = 0.0
    for fake_l, w in zip(fake_logits, w_list, strict=True):
        fl = fake_l[sample_mask].float() if sample_mask is not None else fake_l.float()
        loss = loss + w * F.relu(1.0 - fl).mean()
        w_sum += w
    return loss / max(w_sum, 1e-8)


def normalized_feature_matching_loss(
    real_features: list[list[torch.Tensor]],
    fake_features: list[list[torch.Tensor]],
    *,
    weights: list[float] | None = None,
    sample_mask: torch.Tensor | None = None,
) -> torch.Tensor:
    """Scale-normalized L1 feature matching so every sub-band and depth contributes evenly."""
    if sample_mask is not None and not sample_mask.any():
        return real_features[0][0].new_tensor(0.0)
    w_list = weights if weights is not None else [1.0] * len(real_features)
    loss = real_features[0][0].new_tensor(0.0)
    w_sum = 0.0
    for real_f_list, fake_f_list, w in zip(
        real_features, fake_features, w_list, strict=True
    ):
        for real_f, fake_f in zip(real_f_list, fake_f_list, strict=True):
            rf = (
                real_f[sample_mask].detach().float()
                if sample_mask is not None
                else real_f.detach().float()
            )
            ff = (
                fake_f[sample_mask].float()
                if sample_mask is not None
                else fake_f.float()
            )
            scale = rf.abs().mean().clamp(min=1e-4)
            loss = loss + w * (F.l1_loss(ff, rf) / scale)
            w_sum += w
    return loss / max(w_sum, 1e-8)
