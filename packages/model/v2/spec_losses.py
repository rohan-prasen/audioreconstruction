"""Composite spectral, in-band fidelity, symmetric HF energy, and clean-identity losses for v2."""

from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn

from model.v2.band_split import compress_ms_spec
from model.v2.metrics import si_sdr_db
from model.v2.stft import (
    DEFAULT_HOP_LENGTH,
    DEFAULT_N_FFT,
    DEFAULT_SAMPLE_RATE,
    stereo_to_mid_side,
    waveform_to_ms_spec,
)


def lowpass_zero_phase(
    audio: torch.Tensor,
    cutoff_hz: torch.Tensor,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    trans_hz: float = 300.0,
) -> torch.Tensor:
    """Zero-phase raised-cosine low-pass filter per batch item in float32."""
    with torch.amp.autocast(audio.device.type, enabled=False):
        x = audio.float()
        n = x.shape[-1]
        freqs = torch.fft.rfftfreq(
            n, d=1.0 / sample_rate, device=x.device, dtype=torch.float32
        ).view(1, 1, -1)
        cut = cutoff_hz.float().to(x.device).view(-1, 1, 1)
        ramp = ((freqs - (cut - trans_hz)) / max(trans_hz, 1.0)).clamp(0.0, 1.0)
        lo_mask = 0.5 + 0.5 * torch.cos(torch.pi * ramp)
        # Preserve full spectrum when cutoff >= Nyquist - 1 Hz
        nyq = sample_rate * 0.5
        lo_mask = torch.where(cut >= (nyq - 1.0), torch.ones_like(lo_mask), lo_mask)
        spec = torch.fft.rfft(x, dim=-1) * lo_mask
        return torch.fft.irfft(spec, n=n, dim=-1)


class V2CompositeLoss(nn.Module):
    """Perceptually aligned fidelity loss respecting the Perception-Distortion boundary.

    Combines:
    1. Compressed complex Mid/Side STFT L1 (native generator space).
    2. Multi-resolution true-log + linear STFT loss on BOTH L/R and Mid/Side.
    3. Symmetric HF band log-energy L1 (16-20 kHz & 19.5-22 kHz) — penalizes overshoot equally.
    4. In-band (0..cutoff) waveform L1 + baseline-relative SI-SDR loss (never fights HF phase).
    5. Explicit clean-FLAC identity pass-through penalty on clean training items.
    """

    def __init__(
        self,
        *,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        n_fft: int = DEFAULT_N_FFT,
        hop_length: int = DEFAULT_HOP_LENGTH,
        mr_fft_sizes: tuple[int, ...] = (512, 1024, 2048, 4096),
        compression_eps: float = 1e-6,
        complex_weight: float = 20.0,
        mr_stft_weight: float = 8.0,
        hf_energy_weight: float = 1.0,
        inband_l1_weight: float = 20.0,
        inband_sisdr_weight: float = 1.5,
        identity_weight: float = 25.0,
        rel_inband_weight: float = 0.0,
        band_rel_weight: float = 0.0,
        full_sisdr_weight: float = 0.0,
        full_sisdr_margin_db: float = 0.05,
        quiet_reg_weight: float = 0.0,
        quiet_power_thresh: float = 1e-4,
        hf_window_sec: float = 0.25,
        hf_overshoot_deadzone_db: float = 0.0,
        hf_crop_anchor: bool = False,
        hf_19_weight: float = 0.0,
        si_sdr_margin_db: float = 2.0,
        regression_penalty: float = 3.0,
    ) -> None:
        super().__init__()
        self.sample_rate = sample_rate
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.mr_fft_sizes = mr_fft_sizes
        self.compression_eps = compression_eps
        self.complex_weight = complex_weight
        self.mr_stft_weight = mr_stft_weight
        self.hf_energy_weight = hf_energy_weight
        self.inband_l1_weight = inband_l1_weight
        self.inband_sisdr_weight = inband_sisdr_weight
        self.identity_weight = identity_weight
        self.rel_inband_weight = rel_inband_weight
        self.band_rel_weight = band_rel_weight
        self.full_sisdr_weight = full_sisdr_weight
        self.full_sisdr_margin_db = full_sisdr_margin_db
        self.quiet_reg_weight = quiet_reg_weight
        self.quiet_power_thresh = quiet_power_thresh
        self.hf_window_sec = hf_window_sec
        self.hf_overshoot_deadzone_db = hf_overshoot_deadzone_db
        self.hf_crop_anchor = hf_crop_anchor
        self.hf_19_weight = hf_19_weight
        self.si_sdr_margin_db = si_sdr_margin_db
        self.regression_penalty = regression_penalty

    def _mr_stft_and_hf_energy(
        self, pred_wave: torch.Tensor, targ_wave: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        with torch.amp.autocast(pred_wave.device.type, enabled=False):
            p = pred_wave.float()
            t = targ_wave.float()
            p_views = torch.cat((p, stereo_to_mid_side(p)), dim=1)  # (B, 4, T)
            t_views = torch.cat((t, stereo_to_mid_side(t)), dim=1)
            b, c, length = p_views.shape
            p_flat = p_views.reshape(b * c, length)
            t_flat = t_views.reshape(b * c, length)

            mr_loss = p.new_tensor(0.0)
            hf_energy_loss = p.new_tensor(0.0)
            hf_counted = False

            for n_fft in self.mr_fft_sizes:
                if length < n_fft // 2 + 1:
                    continue
                hop = n_fft // 4
                window = torch.hann_window(
                    n_fft, periodic=True, device=p.device, dtype=torch.float32
                )
                p_mag = torch.stft(
                    p_flat,
                    n_fft=n_fft,
                    hop_length=hop,
                    win_length=n_fft,
                    window=window,
                    center=True,
                    return_complex=True,
                ).abs()
                t_mag = torch.stft(
                    t_flat,
                    n_fft=n_fft,
                    hop_length=hop,
                    win_length=n_fft,
                    window=window,
                    center=True,
                    return_complex=True,
                ).abs()

                mr_loss = mr_loss + F.l1_loss(p_mag, t_mag)
                mr_loss = mr_loss + F.l1_loss(
                    torch.log(p_mag + 1e-5), torch.log(t_mag + 1e-5)
                )

                # Short-window (~0.25s) non-overlapping HF energy consistency (fixes 19.5-20k seam + transient haze)
                if n_fft == self.n_fft:
                    freqs = torch.fft.rfftfreq(
                        n_fft, d=1.0 / self.sample_rate, device=p.device
                    )
                    win_energy = float(window.square().sum().item())
                    p_lr = p_mag.reshape(b, 4, p_mag.shape[-2], -1)[:, :2]
                    t_lr = t_mag.reshape(b, 4, t_mag.shape[-2], -1)[:, :2]
                    n_frames = p_lr.shape[-1]
                    win_frames = (
                        max(1, round(self.hf_window_sec * self.sample_rate / hop))
                        if self.hf_window_sec > 0
                        else n_frames
                    )
                    n_chunks = max(1, n_frames // win_frames)
                    usable = n_chunks * win_frames
                    band_err = p.new_tensor(0.0)
                    w19 = (
                        self.hf_19_weight
                        if self.hf_19_weight > 0.0
                        else (1.3 if self.hf_crop_anchor else 1.0)
                    )
                    band_specs = (
                        (16000.0, 19500.0, 1.0),
                        (19500.0, 22050.0, w19),
                    )
                    w_sum = 0.0
                    dz = self.hf_overshoot_deadzone_db
                    crop_dz = min(dz, 1.0)
                    for lo_hz, hi_hz, b_w in band_specs:
                        mask = (freqs >= lo_hz) & (freqs < hi_hz)
                        if not mask.any():
                            continue
                        p_band = p_lr[:, :, mask, :usable].reshape(
                            b, 2, -1, n_chunks, win_frames
                        )
                        t_band = t_lr[:, :, mask, :usable].reshape(
                            b, 2, -1, n_chunks, win_frames
                        )
                        p_pow = p_band.square().mean(dim=(1, 2, 4)) / win_energy
                        t_pow = t_band.square().mean(dim=(1, 2, 4)) / win_energy
                        # Full 16-bit -100 dBFS floor; symmetric L1 inside deadzone, 4x overshoot wall above deadzone
                        p_db = 10.0 * torch.log10(p_pow.clamp(min=1e-10))
                        t_db = 10.0 * torch.log10(t_pow.clamp(min=1e-10))
                        diff = p_db - t_db
                        win_err = (diff.abs() + 3.0 * F.relu(diff - dz)).mean()
                        if self.hf_crop_anchor:
                            p_crop = (
                                p_lr[:, :, mask, :].square().mean(dim=(1, 2, 3))
                                / win_energy
                            )
                            t_crop = (
                                t_lr[:, :, mask, :].square().mean(dim=(1, 2, 3))
                                / win_energy
                            )
                            cdiff = 10.0 * torch.log10(
                                p_crop.clamp(min=1e-10)
                            ) - 10.0 * torch.log10(t_crop.clamp(min=1e-10))
                            crop_err = (
                                cdiff.abs() + 3.0 * F.relu(cdiff - crop_dz)
                            ).mean()
                            win_err = 0.5 * win_err + 0.5 * crop_err
                        band_err = band_err + b_w * win_err
                        w_sum += b_w
                    hf_energy_loss = band_err / max(w_sum, 1.0)
                    hf_counted = True

            n_valid = max(1, sum(1 for n in self.mr_fft_sizes if length >= n // 2 + 1))
            mr_loss = mr_loss / float(n_valid)
            if not hf_counted:
                hf_energy_loss = p.new_tensor(0.0)
            return mr_loss, hf_energy_loss

    def forward(
        self,
        pred_wave: torch.Tensor,
        targ_wave: torch.Tensor,
        *,
        pred_spec: torch.Tensor | None = None,
        targ_spec: torch.Tensor | None = None,
        input_wave: torch.Tensor | None = None,
        input_spec: torch.Tensor | None = None,
        cutoff_hz: torch.Tensor | None = None,
        is_clean: torch.Tensor | None = None,
    ) -> dict[str, torch.Tensor]:
        if pred_spec is None:
            pred_spec = waveform_to_ms_spec(pred_wave, self.n_fft, self.hop_length)
        if targ_spec is None:
            targ_spec = waveform_to_ms_spec(targ_wave, self.n_fft, self.hop_length)

        comp_pred = compress_ms_spec(pred_spec, eps=self.compression_eps)
        comp_targ = compress_ms_spec(targ_spec, eps=self.compression_eps)
        complex_l1 = F.l1_loss(comp_pred, comp_targ)

        mr_stft, hf_energy = self._mr_stft_and_hf_energy(pred_wave, targ_wave)

        # In-band (0..cutoff) waveform L1 & SI-SDR — protects audible core without fighting HF phase
        if cutoff_hz is None:
            cutoff_hz = torch.full(
                (pred_wave.shape[0],), 15500.0, device=pred_wave.device
            )
        p_in = lowpass_zero_phase(pred_wave, cutoff_hz, self.sample_rate)
        t_in = lowpass_zero_phase(targ_wave, cutoff_hz, self.sample_rate)
        inband_l1 = F.l1_loss(p_in, t_in)

        rel_inband = pred_wave.new_tensor(0.0)
        band_rel = pred_wave.new_tensor(0.0)
        full_sisdr = pred_wave.new_tensor(0.0)
        quiet_reg = pred_wave.new_tensor(0.0)

        if input_wave is not None:
            b_in = lowpass_zero_phase(input_wave, cutoff_hz, self.sample_rate)
            # Only apply baseline-relative losses to non-clean items (clean items have infinite baseline SI-SDR!)
            clean_mask = (
                is_clean.bool().to(pred_wave.device)
                if is_clean is not None
                else torch.zeros(
                    pred_wave.shape[0], dtype=torch.bool, device=pred_wave.device
                )
            )
            lossy_mask = ~clean_mask
            # Exclude near-silent crops from SI-SDR ratio and clamp high baseline SNR to avoid spikes
            active_mask = lossy_mask & (t_in.square().mean(dim=(1, 2)).sqrt() > 1e-4)
            if active_mask.any():
                pred_sdr = si_sdr_db(t_in[active_mask], p_in[active_mask]).clamp(
                    -20.0, 50.0
                )
                base_sdr = (
                    si_sdr_db(t_in[active_mask], b_in[active_mask])
                    .detach()
                    .clamp(-20.0, 45.0)
                )
                delta = (pred_sdr - base_sdr).clamp(min=-10.0)
                inband_sisdr = (
                    F.relu(self.si_sdr_margin_db - delta)
                    + self.regression_penalty * F.relu(-delta)
                ).mean()

                # Error-normalized relative in-band L1 so 256k/320k and quiet crops carry sharp gradient weight
                if self.rel_inband_weight > 0.0:
                    p_err = (
                        (p_in[active_mask] - t_in[active_mask]).abs().mean(dim=(1, 2))
                    )
                    b_err = (
                        (b_in[active_mask] - t_in[active_mask])
                        .abs()
                        .mean(dim=(1, 2))
                        .detach()
                    )
                    ratio = ((p_err + 1e-7) / (b_err + 1e-6)).clamp(max=10.0)
                    rel_inband = (ratio + 3.0 * F.relu(ratio - 1.0)).mean()

                # Per-octave in-band relative MSE regression guard (prevents 4-16k / 15-19k regressions on 256/320k)
                if self.band_rel_weight > 0.0:
                    with torch.amp.autocast(pred_wave.device.type, enabled=False):
                        pf = pred_wave[active_mask].float()
                        tf = targ_wave[active_mask].float()
                        bf = input_wave[active_mask].float()
                        cuts = cutoff_hz[active_mask].float().to(pf.device)
                        n_s = pf.shape[-1]
                        freqs_b = torch.fft.rfftfreq(
                            n_s, d=1.0 / self.sample_rate, device=pf.device
                        )
                        p_fft = torch.fft.rfft(pf, dim=-1)
                        t_fft = torch.fft.rfft(tf, dim=-1)
                        b_fft = torch.fft.rfft(bf, dim=-1)
                        p_diff2 = (p_fft - t_fft).abs().square()
                        b_diff2 = (b_fft - t_fft).abs().square().detach()
                        b_terms: list[torch.Tensor] = []
                        for lo_hz, hi_hz in (
                            (0.0, 4000.0),
                            (4000.0, 8000.0),
                            (8000.0, 15000.0),
                            (15000.0, 19000.0),
                        ):
                            f_msk = (freqs_b >= lo_hz) & (freqs_b < hi_hz)
                            item_ok = cuts >= hi_hz
                            if not (f_msk.any() and item_ok.any()):
                                continue
                            pm = p_diff2[item_ok][:, :, f_msk].mean(dim=(1, 2))
                            bm = b_diff2[item_ok][:, :, f_msk].mean(dim=(1, 2))
                            valid = bm > 1e-11
                            if valid.any():
                                reg_db = (
                                    10.0
                                    * torch.log10(
                                        (pm[valid] + 1e-11) / (bm[valid] + 1e-11)
                                    )
                                ).clamp(-10.0, 20.0)
                                b_terms.append(F.relu(reg_db).mean())
                        if b_terms:
                            band_rel = torch.stack(b_terms).mean()

                # Full-band SI-SDR regression guard so 256k/320k strictly beat MP3 full-band
                if self.full_sisdr_weight > 0.0:
                    p_full = si_sdr_db(
                        targ_wave[active_mask].float(), pred_wave[active_mask].float()
                    ).clamp(-20.0, 50.0)
                    b_full = (
                        si_sdr_db(
                            targ_wave[active_mask].float(),
                            input_wave[active_mask].float(),
                        )
                        .detach()
                        .clamp(-20.0, 45.0)
                    )
                    f_delta = (p_full - b_full).clamp(min=-10.0)
                    full_sisdr = (
                        F.relu(self.full_sisdr_margin_db - f_delta)
                        + 4.0 * F.relu(-f_delta)
                    ).mean()

            # Quiet-passage sub-window regression guard matching diagnostics.py
            if self.quiet_reg_weight > 0.0 and lossy_mask.any():
                length = targ_wave.shape[-1]
                block_len = min(self.sample_rate // 2, max(1, length // 4))
                n_blk = length // block_len
                if n_blk > 0:
                    usable = n_blk * block_len
                    t_blk = (
                        targ_wave[lossy_mask, :, :usable]
                        .float()
                        .reshape(-1, 2, n_blk, block_len)
                    )
                    p_blk = (
                        pred_wave[lossy_mask, :, :usable]
                        .float()
                        .reshape(-1, 2, n_blk, block_len)
                    )
                    b_blk = (
                        input_wave[lossy_mask, :, :usable]
                        .float()
                        .reshape(-1, 2, n_blk, block_len)
                    )
                    t_pwr = t_blk.square().mean(dim=(1, 3))
                    q_mask = (t_pwr > 1e-10) & (t_pwr < self.quiet_power_thresh)
                    if q_mask.any():
                        p_mse = (p_blk - t_blk).square().mean(dim=(1, 3))[q_mask]
                        b_mse = (
                            (b_blk - t_blk).square().mean(dim=(1, 3)).detach()[q_mask]
                        )
                        reg_db = 10.0 * torch.log10((p_mse + 1e-12) / (b_mse + 1e-12))
                        quiet_reg = F.relu(reg_db).mean()
            if not active_mask.any():
                inband_sisdr = pred_wave.new_tensor(0.0)
        else:
            inband_sisdr = F.relu(40.0 - si_sdr_db(t_in, p_in)).mean()

        # Explicit clean-FLAC identity loss on pass-through samples
        identity_loss = pred_wave.new_tensor(0.0)
        if is_clean is not None and input_wave is not None:
            clean_mask = is_clean.bool().to(pred_wave.device)
            if clean_mask.any():
                wave_id = F.l1_loss(
                    pred_wave[clean_mask].float(), input_wave[clean_mask].float()
                )
                if input_spec is not None:
                    comp_in = compress_ms_spec(
                        input_spec[clean_mask], eps=self.compression_eps
                    )
                    spec_id = F.l1_loss(comp_pred[clean_mask], comp_in)
                else:
                    spec_id = pred_wave.new_tensor(0.0)
                identity_loss = wave_id + spec_id

        total = (
            self.complex_weight * complex_l1
            + self.mr_stft_weight * mr_stft
            + self.hf_energy_weight * hf_energy
            + self.inband_l1_weight * inband_l1
            + self.inband_sisdr_weight * inband_sisdr
            + self.identity_weight * identity_loss
            + self.rel_inband_weight * rel_inband
            + self.band_rel_weight * band_rel
            + self.full_sisdr_weight * full_sisdr
            + self.quiet_reg_weight * quiet_reg
        )
        return {
            "total": total,
            "complex_l1": complex_l1,
            "mr_stft": mr_stft,
            "hf_energy": hf_energy,
            "inband_l1": inband_l1,
            "inband_sisdr": inband_sisdr,
            "identity": identity_loss,
            "rel_inband": rel_inband,
            "band_rel": band_rel,
            "full_sisdr": full_sisdr,
            "quiet_reg": quiet_reg,
        }
