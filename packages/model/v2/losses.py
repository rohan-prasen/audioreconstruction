from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn

from model.v2.metrics import si_sdr_db


class MultiResolutionSTFTLoss(nn.Module):
    """Full-band + high-frequency (>= hf_cutoff_hz) STFT loss in float32."""

    def __init__(
        self,
        fft_sizes: tuple[int, ...] = (512, 1024, 2048, 4096),
        sample_rate: int = 44100,
        hf_cutoff_hz: float = 12000.0,
    ) -> None:
        super().__init__()
        self.fft_sizes = fft_sizes
        self.sample_rate = sample_rate
        self.hf_cutoff_hz = hf_cutoff_hz

    def forward(
        self, predicted: torch.Tensor, target: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        with torch.amp.autocast(predicted.device.type, enabled=False):
            b, c, t = predicted.shape
            pred_flat = predicted.float().reshape(b * c, t)
            targ_flat = target.float().reshape(b * c, t)

            full_loss = pred_flat.new_tensor(0.0)
            hf_loss = pred_flat.new_tensor(0.0)
            for n_fft in self.fft_sizes:
                hop = n_fft // 4
                window = torch.hann_window(
                    n_fft, device=predicted.device, dtype=torch.float32
                )
                pred_mag = torch.stft(
                    pred_flat,
                    n_fft=n_fft,
                    hop_length=hop,
                    window=window,
                    return_complex=True,
                ).abs()
                targ_mag = torch.stft(
                    targ_flat,
                    n_fft=n_fft,
                    hop_length=hop,
                    window=window,
                    return_complex=True,
                ).abs()

                full_loss = full_loss + F.l1_loss(pred_mag, targ_mag)
                full_loss = full_loss + F.l1_loss(
                    torch.log(pred_mag + 1e-5), torch.log(targ_mag + 1e-5)
                )

                freqs = torch.fft.rfftfreq(
                    n_fft, d=1.0 / self.sample_rate, device=predicted.device
                )
                hf_mask = freqs >= self.hf_cutoff_hz
                if hf_mask.any():
                    p_hf = pred_mag[:, hf_mask, :]
                    t_hf = targ_mag[:, hf_mask, :]
                    hf_loss = hf_loss + F.l1_loss(p_hf, t_hf)
                    hf_loss = hf_loss + F.l1_loss(
                        torch.log(p_hf + 1e-5), torch.log(t_hf + 1e-5)
                    )

            scale = float(len(self.fft_sizes))
            return full_loss / scale, hf_loss / scale


class FidelityLoss(nn.Module):
    """Fidelity-first baseline-relative waveform + SI-SDR + multi-resolution STFT + HF loss."""

    def __init__(
        self,
        fft_sizes: tuple[int, ...] = (512, 1024, 2048, 4096),
        sample_rate: int = 44100,
        waveform_l1_weight: float = 6.0,
        si_sdr_loss_weight: float = 3.0,
        spectral_loss_weight: float = 12.0,
        hf_spectral_weight: float = 8.0,
        si_sdr_cap_db: float = 40.0,
        si_sdr_margin_db: float = 3.0,
        regression_penalty: float = 3.0,
    ) -> None:
        super().__init__()
        self.stft = MultiResolutionSTFTLoss(
            fft_sizes=fft_sizes, sample_rate=sample_rate
        )
        self.waveform_l1_weight = waveform_l1_weight
        self.si_sdr_loss_weight = si_sdr_loss_weight
        self.spectral_loss_weight = spectral_loss_weight
        self.hf_spectral_weight = hf_spectral_weight
        self.si_sdr_cap_db = si_sdr_cap_db
        self.si_sdr_margin_db = si_sdr_margin_db
        self.regression_penalty = regression_penalty

    def forward(
        self,
        predicted: torch.Tensor,
        target: torch.Tensor,
        baseline: torch.Tensor | None = None,
    ) -> dict[str, torch.Tensor]:
        pred_f = predicted.float()
        targ_f = target.float()
        if baseline is not None:
            base_f = baseline.float()
            pred_err = (pred_f - targ_f).abs().mean(dim=(1, 2))
            base_err = (base_f - targ_f).abs().mean(dim=(1, 2)).detach()
            wave_l1 = (pred_err / base_err.clamp(min=1e-5)).mean()
            delta = si_sdr_db(targ_f, pred_f) - si_sdr_db(targ_f, base_f).detach()
            si_sdr_loss = (
                F.relu(self.si_sdr_margin_db - delta)
                + self.regression_penalty * F.relu(-delta)
            ).mean()
        else:
            wave_l1 = F.l1_loss(pred_f, targ_f)
            si_sdr_loss = F.relu(self.si_sdr_cap_db - si_sdr_db(targ_f, pred_f)).mean()

        spec, hf_spec = self.stft(predicted, target)
        total = (
            self.waveform_l1_weight * wave_l1
            + self.si_sdr_loss_weight * si_sdr_loss
            + self.spectral_loss_weight * spec
            + self.hf_spectral_weight * hf_spec
        )
        return {
            "total": total,
            "wave_l1": wave_l1,
            "si_sdr_loss": si_sdr_loss,
            "spec": spec,
            "hf_spec": hf_spec,
        }
