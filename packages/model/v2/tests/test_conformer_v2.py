"""Comprehensive unit, DSP, ONNX parity, and 2-stage GAN tests for Band-Split Conformer v2."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch
from model.v2.band_split import (
    BandSplitConformerConfig,
    BandSplitConformerGenerator,
    compress_ms_spec,
    decompress_ms_spec,
    export_v2_onnx,
)
from model.v2.degradation import (
    CLEAN_PROFILE,
    CodecProfile,
    discover_lossless_tracks,
    encode_decode_mp3_crop,
    split_records_by_artist,
)
from model.v2.discriminators import (
    CompositeDiscriminator,
    hinge_discriminator_loss,
    hinge_generator_loss,
    normalized_feature_matching_loss,
)
from model.v2.eval_metrics import (
    clamped_lsd_db,
    evaluate_track_metrics,
    mel_ssim_score,
    summarize_profile,
)
from model.v2.infer import (
    create_blind_listening_kit,
    reconstruct_waveform,
    reconstruct_waveform_onnx,
)
from model.v2.spec_losses import V2CompositeLoss
from model.v2.stft import (
    mid_side_to_stereo,
    ms_spec_to_waveform,
    overlap_add_spectrogram,
    stereo_to_mid_side,
    track_peak_normalize,
    waveform_to_ms_spec,
)
from model.v2.train_gan import TrainGANConfig, run_gan_training
from safetensors.torch import load_file, save_file


def _tiny_cfg() -> BandSplitConformerConfig:
    # Small fast config covering n_fft=256 (129 bins) with 4 bands
    return BandSplitConformerConfig(
        n_fft=256,
        hop_length=64,
        num_frames=32,
        dim=24,
        depth=2,
        heads=4,
        ffn_mult=2,
        conv_kernel_size=3,
        band_widths=(32, 32, 32, 33),
    )


def test_mid_side_and_stft_exact_roundtrip():
    torch.manual_seed(0)
    x = torch.randn(2, 2, 16384)
    ms = stereo_to_mid_side(x)
    # Energy preserved identically by unitary transform
    torch.testing.assert_close(
        ms.square().sum(), x.square().sum(), atol=1e-4, rtol=1e-5
    )
    torch.testing.assert_close(mid_side_to_stereo(ms), x, atol=1e-6, rtol=1e-6)

    spec = waveform_to_ms_spec(x, n_fft=2048, hop_length=512)
    assert spec.shape[:3] == (2, 4, 1025)
    y = ms_spec_to_waveform(spec, length=x.shape[-1], n_fft=2048, hop_length=512)
    torch.testing.assert_close(y, x, atol=1e-5, rtol=1e-5)


def test_compression_bijection_and_zero_init_identity():
    cfg = _tiny_cfg()
    gen = BandSplitConformerGenerator(cfg)
    spec = torch.randn(2, 4, cfg.n_freqs, cfg.num_frames)
    spec[:, :, -20:, :] *= 1e-4
    spec[:, :, -5:, :] = 0.0

    rec = decompress_ms_spec(
        compress_ms_spec(spec, cfg.compression_eps), cfg.compression_eps
    )
    torch.testing.assert_close(rec, spec, atol=1e-5, rtol=1e-4)

    gen.eval()
    with torch.no_grad():
        out = gen(spec)
    torch.testing.assert_close(out, spec, atol=5e-5, rtol=1e-4)

    # Gradients flow to encoders, blocks, decoders, and gates
    gen.train()
    target = spec + 0.05 * torch.randn_like(spec)
    loss = torch.nn.functional.l1_loss(gen(spec), target)
    loss.backward()
    for dec in gen.decoders:
        assert dec.mlp[-1].weight.grad is not None
        assert dec.mlp[-1].weight.grad.abs().sum().item() > 0.0


def test_onnx_export_and_full_song_parity(tmp_path: Path):
    cfg = _tiny_cfg()
    gen = BandSplitConformerGenerator(cfg)
    for dec in gen.decoders:
        torch.nn.init.normal_(dec.mlp[-1].weight, std=0.02)

    onnx_path = export_v2_onnx(
        gen, tmp_path / "onnx_out", verify=True, verify_batches=(1, 3, 5), atol=1e-4
    )
    assert onnx_path.is_file()
    loaded_cfg = BandSplitConformerConfig.load(tmp_path / "onnx_out" / "config.json")
    assert loaded_cfg == cfg

    # Verify track-level PyTorch vs ONNX full-song reconstruction parity on arbitrary non-multiple length
    torch.manual_seed(7)
    song = 0.4 * torch.randn(2, 5123)
    # Append quiet -40 dB tail to confirm track-level normalization does not blow up silence
    song[:, 3500:] *= 0.01
    pt_out = reconstruct_waveform(gen.eval(), song, batch_size=2)
    ort_out = reconstruct_waveform_onnx(onnx_path, cfg, song, batch_size=2)
    assert pt_out.shape == song.shape
    torch.testing.assert_close(ort_out, pt_out, atol=2e-4, rtol=1e-3)

    # Verify overlap-add exact identity on short and long tracks
    spec = waveform_to_ms_spec(
        song.unsqueeze(0), n_fft=cfg.n_fft, hop_length=cfg.hop_length
    )[0]
    ola = overlap_add_spectrogram(
        spec, lambda b: b, window_frames=cfg.num_frames, batch_size=2
    )
    torch.testing.assert_close(ola, spec, atol=1e-5, rtol=1e-5)

    # Verify silence safety
    zeros = torch.zeros(2, 2048)
    assert not reconstruct_waveform(gen.eval(), zeros).any()
    norm_z, peak_z = track_peak_normalize(zeros)
    assert peak_z == 0.0 and not norm_z.any()


def test_composite_discriminator_weightnorm_safetensors_and_hinge(tmp_path: Path):
    disc = CompositeDiscriminator(
        fft_sizes=(256, 512), periods=(2, 3, 5), stft_channels=8, mpd_base_channels=8
    )
    has_bn = any(
        isinstance(m, (torch.nn.BatchNorm1d, torch.nn.BatchNorm2d))
        for m in disc.modules()
    )
    assert not has_bn

    real = torch.randn(2, 2, 4096)
    fake = real + 0.05 * torch.randn_like(real)
    rl, rf = disc(real)
    fl, ff = disc(fake)
    assert len(rl) == 2 * 6 + 3  # 2 STFT resolutions x 6 sub-bands + 3 MPD periods
    assert torch.isfinite(hinge_discriminator_loss(rl, fl))
    assert torch.isfinite(hinge_generator_loss(fl))
    assert torch.isfinite(normalized_feature_matching_loss(rf, ff))

    # Safetensors save/load roundtrip with weight_norm parametrizations
    ckpt = tmp_path / "disc.safetensors"
    save_file(disc.state_dict(), ckpt)
    disc2 = CompositeDiscriminator(
        fft_sizes=(256, 512), periods=(2, 3, 5), stft_channels=8, mpd_base_channels=8
    )
    disc2.load_state_dict(load_file(ckpt))
    rl2, _ = disc2(real)
    for a, b in zip(rl, rl2, strict=True):
        torch.testing.assert_close(a, b, atol=1e-6, rtol=1e-6)


def test_composite_loss_identity_and_clamped_lsd_gate():
    loss_fn = V2CompositeLoss(mr_fft_sizes=(256, 512), n_fft=512, hop_length=128)
    t = torch.linspace(0, 0.25, 11025)
    ref = torch.stack(
        [torch.sin(2 * np.pi * 440 * t), torch.sin(2 * np.pi * 880 * t)]
    ).unsqueeze(0)
    mp3 = ref + 0.04 * torch.randn_like(ref)

    # Identical prediction on clean pass-through yields ~0 total loss
    zero = loss_fn(
        ref,
        ref,
        input_wave=ref,
        cutoff_hz=torch.tensor([22050.0]),
        is_clean=torch.tensor([True]),
    )
    assert zero["total"].item() < 1e-4

    # Distorting a clean pass-through item triggers identity loss
    dirty_clean = loss_fn(
        mp3,
        ref,
        input_wave=ref,
        cutoff_hz=torch.tensor([22050.0]),
        is_clean=torch.tensor([True]),
    )
    assert dirty_clean["identity"].item() > 0.02

    # Clamped -80 dB LSD stays bounded on pure silence differences (no -160 dB explosion)
    lsd_val = clamped_lsd_db(
        ref, torch.zeros_like(ref), n_fft=512, floor_db=-80.0
    ).item()
    assert 0.0 < lsd_val < 90.0
    assert mel_ssim_score(ref, ref, n_fft=512).item() == pytest.approx(1.0, abs=1e-4)

    # Graduation gate rejects HF overshoot > +2.0 dB even when LSD closes > 50%
    good_row = {
        "orig_hf16_rel_db": -30.0,
        "orig_hf19_5_rel_db": -35.0,
        "inband_si_sdr_delta": 0.25,
        "inband_snr_recon": 30.0,
        "lsd80_mp3": 12.0,
        "lsd80_recon": 4.0,
        "hf16_mp3": -10.0,
        "hf16_recon": -3.0,
        "hf19_5_mp3": -12.0,
        "hf19_5_recon": -4.0,
        "spec_sim_recon": 99.8,
        "spec_sim_delta": 0.05,
        "mel_ssim_delta": 0.02,
    }
    assert summarize_profile([good_row], "128")["passes"] == 1.0
    overshot = dict(good_row, orig_hf16_rel_db=-64.0, hf16_recon=3.5)
    assert summarize_profile([good_row, overshot], "128")["passes"] == 0.0
    assert summarize_profile([good_row, overshot], "128")["gate_hf_overshoot"] == 0.0

    # Full track evaluator runs cleanly
    metrics = evaluate_track_metrics(
        ref[0],
        mp3[0],
        ref[0] + 0.01 * torch.randn_like(ref[0]),
        profile="128",
        n_fft=512,
    )
    assert metrics["inband_si_sdr_delta"] > 5.0
    assert metrics["lsd80_delta"] < 0.0


def test_on_the_fly_cbr_vbr_zero_lag_and_ood_exclusion(tmp_path: Path):
    sr = 44100
    rng = np.random.default_rng(123)
    wav = (0.3 * rng.standard_normal((2, sr))).astype(np.float32)
    wav[:, sr // 2] = 0.95
    t_wav = torch.from_numpy(wav)

    for prof in (
        CodecProfile("128", ("-b:a", "128k"), 15500.0),
        CodecProfile("v2", ("-q:a", "2"), 18000.0),
        CLEAN_PROFILE,
    ):
        out = encode_decode_mp3_crop(t_wav, prof, sample_rate=sr)
        assert out.shape == t_wav.shape
        ref_seg = wav[0, sr // 2 - 1500 : sr // 2 + 1500]
        dec_seg = out[0, sr // 2 - 1500 : sr // 2 + 1500].numpy()
        lag = int(
            np.argmax(np.correlate(dec_seg, ref_seg, mode="full")) - (len(ref_seg) - 1)
        )
        assert lag == 0

    # Verify Wikimedia OOD exclusion catches matching stem
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    sf.write(bad_dir / "goldberg.flac", wav.T, sr, subtype="PCM_16")
    with pytest.raises(ValueError, match="OOD leakage"):
        discover_lossless_tracks((bad_dir,), verify_ood_exclusion=True)


def test_blind_listening_kit_hides_answers_and_level_matches(tmp_path: Path):
    sr = 44100
    t = torch.linspace(0, 2.0, sr * 2)
    orig = 0.4 * torch.stack(
        [torch.sin(2 * np.pi * 440 * t), torch.sin(2 * np.pi * 660 * t)]
    )
    mapping = create_blind_listening_kit(
        tmp_path,
        "track_x",
        "128",
        orig,
        orig * 1.5,
        orig * 0.5,
        sample_rate=sr,
        duration_s=1,
    )
    clip_dir = tmp_path / "clips" / "track_x" / "128"
    files = sorted(p.name for p in clip_dir.glob("*.flac"))
    assert files == ["clip_a.flac", "clip_b.flac", "clip_c.flac"]
    assert set(mapping.values()) == {"original", "mp3", "v2"}
    assert not (clip_dir / "answer_key.json").exists()

    waves = [sf.read(clip_dir / f)[0] for f in files]
    for w in waves:
        assert np.abs(w - waves[0]).max() < 1e-4


def test_two_stage_conformer_gan_training_smoke(tmp_path: Path):
    sr = 44100
    lossless_dir = tmp_path / "lossless"
    lossless_dir.mkdir()
    t = np.linspace(0, 0.25, int(sr * 0.25), endpoint=False, dtype=np.float32)
    meta = []
    for idx in range(4):
        stem = f"synth__artist{idx}__track{idx}"
        sig = 0.4 * np.stack(
            [
                np.sin(2 * np.pi * (440 + idx * 40) * t),
                np.sin(2 * np.pi * (660 + idx * 40) * t),
            ],
            axis=1,
        )
        sf.write(lossless_dir / f"{stem}.flac", sig, sr, subtype="PCM_16")
        meta.append({"stem": stem, "artist": f"Artist {idx}", "genre": "classical"})
    meta_path = tmp_path / "meta.json"
    meta_path.write_text(json.dumps(meta))

    records = discover_lossless_tracks((lossless_dir,), metadata_paths=(meta_path,))
    tr, va = split_records_by_artist(records, val_split=0.25, seed=42)
    assert len(tr) == 3 and len(va) == 1
    assert {r.artist for r in tr}.isdisjoint({r.artist for r in va})

    mcfg = _tiny_cfg()
    # Stage 1 fidelity pretrain
    ckpt_s1 = tmp_path / "ckpt_s1"
    tcfg_s1 = TrainGANConfig(
        epochs=1,
        batch_size=2,
        crops_per_track=1,
        adversarial=False,
        val_interval=1,
        checkpoint_interval=1,
        num_workers=0,
        log_interval=0,
        warmup_steps=1,
    )
    hist1 = run_gan_training(
        mcfg,
        tcfg_s1,
        (lossless_dir,),
        ckpt_s1,
        metadata_paths=(meta_path,),
        val_cache_dir=tmp_path / "val_cache",
    )
    assert len(hist1) == 1
    assert (ckpt_s1 / "best" / "ema_generator.safetensors").is_file()
    assert (ckpt_s1 / "best" / "config.json").is_file()

    # Stage 2 composite GAN fine-tune initialized from Stage 1 EMA (adv_warmup_epochs=0 -> active epoch 1!)
    ckpt_s2 = tmp_path / "ckpt_s2"
    tcfg_s2 = TrainGANConfig(
        epochs=1,
        batch_size=2,
        crops_per_track=1,
        lr_generator=5e-5,
        adversarial=True,
        adv_warmup_epochs=0,
        val_interval=1,
        checkpoint_interval=1,
        num_workers=0,
        log_interval=0,
        warmup_steps=1,
    )
    hist2 = run_gan_training(
        mcfg,
        tcfg_s2,
        (lossless_dir,),
        ckpt_s2,
        metadata_paths=(meta_path,),
        val_cache_dir=tmp_path / "val_cache",
        init_generator=ckpt_s1 / "best",
        disc_fft_sizes=(256,),
        disc_periods=(2, 3),
    )
    assert len(hist2) == 1
    assert hist2[0]["d_loss"] > 0.0
    assert hist2[0]["adv"] > 0.0
    assert (ckpt_s2 / "final" / "discriminator.safetensors").is_file()


def test_curate_data_license_ood_and_fake_flac_guards():
    from model.v2.curate_data import (
        _is_allowed_license,
        _is_fake_flac_or_corrupt,
        _is_forbidden_ood,
    )

    assert _is_allowed_license("http://creativecommons.org/publicdomain/zero/1.0/")
    assert _is_allowed_license("https://creativecommons.org/licenses/by/4.0/")
    assert _is_allowed_license("CC-BY-SA-4.0")
    assert not _is_allowed_license("http://creativecommons.org/licenses/by-nc/4.0/")
    assert not _is_allowed_license("http://creativecommons.org/licenses/by-nd/4.0/")
    assert not _is_allowed_license("")

    assert _is_forbidden_ood("Bach_GoldbergVariations/01_Aria.flac")
    assert _is_forbidden_ood("Mozart_SymphonyNo.40inGMinor/01.flac")
    assert _is_forbidden_ood("Palestrina_Missa_Papae_Marcelli.flac")
    assert not _is_forbidden_ood("Brahms_SymphonyNo.2inDMajor/01.flac")

    sr = 44100
    rng = np.random.default_rng(0)
    # Full-band white noise is valid lossless stereo
    fullband = (0.2 * rng.standard_normal((sr * 21, 2))).astype(np.float32)
    bad, _ = _is_fake_flac_or_corrupt(fullband, sr)
    assert not bad

    # Brickwall 15.5 kHz low-passed white noise is rejected as a fake FLAC
    spec = np.fft.rfft(fullband, axis=0)
    freqs = np.fft.rfftfreq(fullband.shape[0], d=1.0 / sr)
    spec[freqs > 15500.0] = 0.0
    brickwall = np.fft.irfft(spec, n=fullband.shape[0], axis=0).astype(np.float32)
    bad_bw, reason = _is_fake_flac_or_corrupt(brickwall, sr)
    assert bad_bw and "brickwall" in reason


def test_stage2_high_bitrate_losses_hf_weights_and_d_warmup(tmp_path: Path):
    # 1. Verify relative in-band L1, full-band SI-SDR guard, and quiet-window regression penalty
    loss_fn = V2CompositeLoss(
        mr_fft_sizes=(256, 512),
        n_fft=512,
        hop_length=128,
        rel_inband_weight=1.5,
        full_sisdr_weight=1.5,
        quiet_reg_weight=1.0,
    )
    sr = 44100
    t = torch.linspace(0, 1.0, sr)
    ref = torch.stack(
        [0.2 * torch.sin(2 * np.pi * 440 * t), 0.2 * torch.sin(2 * np.pi * 660 * t)]
    ).unsqueeze(0)
    # Second half is a quiet passage (-50 dBFS)
    ref[:, :, sr // 2 :] *= 0.015
    mp3 = ref + 0.002 * torch.randn_like(ref)
    mp3[:, :, sr // 2 :] = ref[:, :, sr // 2 :] + 1e-4 * torch.randn_like(
        ref[:, :, sr // 2 :]
    )
    worse_quiet = mp3.clone()
    worse_quiet[:, :, sr // 2 :] += 8e-4 * torch.randn_like(ref[:, :, sr // 2 :])

    out_better = loss_fn(
        ref,
        ref,
        input_wave=mp3,
        cutoff_hz=torch.tensor([19500.0]),
        is_clean=torch.tensor([False]),
    )
    out_worse = loss_fn(
        worse_quiet,
        ref,
        input_wave=mp3,
        cutoff_hz=torch.tensor([19500.0]),
        is_clean=torch.tensor([False]),
    )
    assert out_worse["quiet_reg"].item() > 1.0
    assert out_better["quiet_reg"].item() == pytest.approx(0.0, abs=1e-5)
    assert out_worse["rel_inband"].item() > out_better["rel_inband"].item()
    assert out_worse["full_sisdr"].item() > out_better["full_sisdr"].item()

    # 2. Verify CompositeDiscriminator HF weights and clean-sample masking
    disc = CompositeDiscriminator(
        fft_sizes=(256,), periods=(2, 3), stft_channels=8, mpd_base_channels=8
    )
    assert len(disc.hf_loss_weights) == 6 + 2
    assert disc.hf_loss_weights[4] == 2.0 and disc.hf_loss_weights[5] == 2.0
    real = torch.randn(2, 2, 4096)
    fake = real + 0.05 * torch.randn_like(real)
    _rl, rf = disc(real)
    fl, ff = disc(fake)
    all_clean_mask = torch.tensor([False, False])
    assert (
        hinge_generator_loss(
            fl, weights=disc.hf_loss_weights, sample_mask=all_clean_mask
        ).item()
        == 0.0
    )
    assert (
        normalized_feature_matching_loss(
            rf, ff, weights=disc.hf_loss_weights, sample_mask=all_clean_mask
        ).item()
        == 0.0
    )

    # 3. Verify Stage 2 D-only warmup (Epoch 1) + ramped joint GAN (Epoch 2) + band-limited mix
    lossless_dir = tmp_path / "lossless"
    lossless_dir.mkdir()
    ts = np.linspace(0, 0.25, int(sr * 0.25), endpoint=False, dtype=np.float32)
    meta = []
    for idx in range(4):
        stem = f"synth__s2artist{idx}__t{idx}"
        sig = 0.4 * np.stack(
            [np.sin(2 * np.pi * (440 + idx * 50) * ts), np.sin(2 * np.pi * 880 * ts)],
            axis=1,
        )
        sf.write(lossless_dir / f"{stem}.flac", sig, sr, subtype="PCM_16")
        meta.append({"stem": stem, "artist": f"S2Artist {idx}", "genre": "jazz"})
    meta_path = tmp_path / "meta.json"
    meta_path.write_text(json.dumps(meta))

    mcfg = _tiny_cfg()
    tcfg = TrainGANConfig(
        epochs=2,
        batch_size=2,
        crops_per_track=2,
        lr_generator=5e-5,
        lr_discriminator=1e-4,
        adversarial=True,
        d_warmup_epochs=1,
        adv_ramp_epochs=1,
        adv_loss_weight=0.25,
        feature_match_weight=3.0,
        hf_subband_weights=True,
        d_skip_threshold=0.15,
        high_bitrate_focus=True,
        bandlimit_prob=0.20,
        rel_inband_weight=1.5,
        full_sisdr_weight=1.5,
        quiet_reg_weight=1.0,
        val_interval=1,
        checkpoint_interval=2,
        num_workers=0,
        log_interval=0,
        warmup_steps=1,
    )
    hist = run_gan_training(
        mcfg,
        tcfg,
        (lossless_dir,),
        tmp_path / "ckpt_s2_full",
        metadata_paths=(meta_path,),
        val_cache_dir=tmp_path / "val_cache",
        disc_fft_sizes=(256,),
        disc_periods=(2, 3),
    )
    assert len(hist) == 2
    # Epoch 1 is D-only warmup: D trains (> 0), G adversarial term is 0
    assert hist[0]["d_loss"] > 0.0 and hist[0]["adv"] == 0.0
    # Epoch 2 activates ramped joint GAN
    assert hist[1]["d_loss"] > 0.0 and hist[1]["adv"] > 0.0

    # 4. Verify Stage 2.5 deadzoned HF crop anchor + -35 dBFS quiet threshold + D warm-start
    loss_dz = V2CompositeLoss(
        mr_fft_sizes=(256, 512),
        n_fft=512,
        hop_length=128,
        hf_overshoot_deadzone_db=1.5,
        hf_crop_anchor=True,
        quiet_reg_weight=6.0,
        quiet_power_thresh=3.16e-4,
    )
    loss_nodz = V2CompositeLoss(
        mr_fft_sizes=(256, 512),
        n_fft=512,
        hop_length=128,
        hf_overshoot_deadzone_db=0.0,
        hf_crop_anchor=True,
    )
    # Create high-frequency tone at 18 kHz and overshoot it by +1.0 dB vs +8.0 dB
    hf_ref = (0.05 * torch.sin(2 * np.pi * 18000 * t)).repeat(1, 2, 1)
    hf_over1 = hf_ref * (10.0 ** (1.0 / 20.0))
    hf_over8 = hf_ref * (10.0 ** (8.0 / 20.0))
    e1_dz = loss_dz(hf_over1, hf_ref)["hf_energy"].item()
    e1_nodz = loss_nodz(hf_over1, hf_ref)["hf_energy"].item()
    e8_dz = loss_dz(hf_over8, hf_ref)["hf_energy"].item()
    assert e1_dz < e1_nodz
    assert e8_dz > e1_dz * 5.0

    # Stage 2.5 warm-start from Stage 2 checkpoint loads G + EMA + D cleanly
    tcfg_s25 = TrainGANConfig(
        epochs=1,
        batch_size=2,
        crops_per_track=1,
        lr_generator=2e-5,
        lr_discriminator=4e-5,
        adversarial=True,
        d_warmup_epochs=0,
        adv_ramp_epochs=0,
        hf_energy_weight=1.6,
        hf_overshoot_deadzone_db=1.5,
        hf_crop_anchor=True,
        full_sisdr_weight=0.8,
        full_sisdr_margin_db=0.02,
        quiet_reg_weight=6.0,
        quiet_power_thresh=3.16e-4,
        quiet_boost=True,
        high_bitrate_focus=True,
        bandlimit_prob=0.10,
        val_interval=1,
        checkpoint_interval=1,
        num_workers=0,
        log_interval=0,
        warmup_steps=1,
    )
    hist25 = run_gan_training(
        mcfg,
        tcfg_s25,
        (lossless_dir,),
        tmp_path / "ckpt_s25",
        metadata_paths=(meta_path,),
        val_cache_dir=tmp_path / "val_cache",
        init_generator=tmp_path / "ckpt_s2_full" / "final",
        disc_fft_sizes=(256,),
        disc_periods=(2, 3),
    )
    assert len(hist25) == 1 and hist25[0]["d_loss"] > 0.0 and hist25[0]["adv"] > 0.0


def test_stage26_physics_gates_band_rel_guard_and_onnx_parity(tmp_path: Path):
    # 1. Backward-compatible config load (older config.json lacking gate keys defaults to 0.0)
    legacy_cfg = _tiny_cfg()
    legacy_path = tmp_path / "legacy_config.json"
    legacy_cfg.save(legacy_path)
    raw = json.loads(legacy_path.read_text())
    raw.pop("frame_gate_power", None)
    raw.pop("side_gate_ratio", None)
    legacy_path.write_text(json.dumps(raw))
    loaded_legacy = BandSplitConformerConfig.load(legacy_path)
    assert loaded_legacy.frame_gate_power == 0.0
    assert loaded_legacy.side_gate_ratio == 0.0

    # 2. Physics frame_gate + side_gate: exact mono preservation, silence suppression, ONNX opset 18 parity
    gated_cfg = BandSplitConformerConfig(
        n_fft=256,
        hop_length=64,
        num_frames=32,
        dim=24,
        depth=2,
        heads=4,
        ffn_mult=2,
        conv_kernel_size=3,
        band_widths=(32, 32, 32, 33),
        frame_gate_power=1.2e-3,
        side_gate_ratio=1e-6,
    )
    gen = BandSplitConformerGenerator(gated_cfg).eval()
    for dec in gen.decoders:
        torch.nn.init.normal_(dec.mlp[-1].weight, std=0.05)
        torch.nn.init.normal_(dec.mlp[-1].bias, std=0.05)

    # Pure mono input (Side == 0): Side output must stay strictly zero!
    torch.manual_seed(11)
    mono_spec = torch.randn(1, 4, gated_cfg.n_freqs, gated_cfg.num_frames)
    mono_spec[:, 2:4] = 0.0
    with torch.no_grad():
        mono_out = gen(mono_spec)
    assert mono_out[:, 2:4].abs().max().item() < 1e-7
    assert (mono_out[:, 0:2] - mono_spec[:, 0:2]).abs().max().item() > 1e-4

    # Near-silent frames (-80 dBFS) must have residual heavily suppressed relative to loud frames
    quiet_spec = torch.randn(1, 4, gated_cfg.n_freqs, gated_cfg.num_frames) * 1e-4
    with torch.no_grad():
        quiet_out = gen(quiet_spec)
    assert (quiet_out - quiet_spec).abs().max().item() < 1e-5

    # Exact zero input produces exact zero output (no NaN)
    zero_out = gen(torch.zeros(1, 4, gated_cfg.n_freqs, gated_cfg.num_frames))
    assert torch.isfinite(zero_out).all() and zero_out.abs().max().item() == 0.0

    # ONNX opset 18 export + ORT CPU parity across batches (1, 3, 8)
    onnx_path = export_v2_onnx(
        gen, tmp_path / "onnx_gated", verify=True, verify_batches=(1, 3, 8), atol=1e-4
    )
    assert onnx_path.is_file()
    reloaded = BandSplitConformerConfig.load(tmp_path / "onnx_gated" / "config.json")
    assert reloaded.frame_gate_power == pytest.approx(1.2e-3)
    assert reloaded.side_gate_ratio == pytest.approx(1e-6)

    # 3. Per-octave band_rel_weight guard catches 8-15 kHz regression even when 0-4 kHz improves
    sr = 44100
    t = torch.linspace(0, 0.5, sr // 2)
    ref = torch.stack(
        [
            0.3 * torch.sin(2 * np.pi * 440 * t)
            + 0.03 * torch.sin(2 * np.pi * 11000 * t),
            0.3 * torch.sin(2 * np.pi * 660 * t)
            + 0.03 * torch.sin(2 * np.pi * 11000 * t),
        ]
    ).unsqueeze(0)
    mp3 = ref + 0.002 * torch.sin(2 * np.pi * 11000 * t).view(1, 1, -1)
    bad_pred = ref + 0.012 * torch.sin(2 * np.pi * 11000 * t).view(1, 1, -1)
    good_pred = ref + 0.0005 * torch.sin(2 * np.pi * 11000 * t).view(1, 1, -1)
    loss_fn = V2CompositeLoss(
        mr_fft_sizes=(256, 512),
        n_fft=512,
        hop_length=128,
        rel_inband_weight=2.5,
        band_rel_weight=1.5,
        hf_overshoot_deadzone_db=1.8,
        hf_crop_anchor=True,
        hf_19_weight=1.6,
    )
    bad_res = loss_fn(bad_pred, ref, input_wave=mp3, cutoff_hz=torch.tensor([19500.0]))
    good_res = loss_fn(
        good_pred, ref, input_wave=mp3, cutoff_hz=torch.tensor([19500.0])
    )
    assert bad_res["band_rel"].item() > 5.0
    assert good_res["band_rel"].item() == pytest.approx(0.0, abs=1e-6)
    assert bad_res["rel_inband"].item() > good_res["rel_inband"].item()

    # 4. Verify mono_narrow_prob augmentation produces exact mono crops cleanly
    from model.v2.degradation import OnTheFlyDegradationDataset, TrackRecord

    lossless_dir = tmp_path / "mono_ds"
    lossless_dir.mkdir()
    ts = np.arange(sr * 2, dtype=np.float32) / sr
    stereo = 0.4 * np.stack(
        [np.sin(2 * np.pi * 440 * ts), np.sin(2 * np.pi * 990 * ts)], axis=1
    )
    flac_path = lossless_dir / "stereo_test.flac"
    sf.write(flac_path, stereo, sr, subtype="PCM_16")
    rec = TrackRecord(
        stem="stereo_test",
        path=flac_path,
        artist="Test",
        genre="pop",
        source="test",
        frames=len(ts),
        peak=0.4,
    )
    ds = OnTheFlyDegradationDataset(
        [rec],
        segment_length=sr,
        crops_per_track=1,
        clean_prob=1.0,
        mono_narrow_prob=1.0,
        gain_augment=False,
    )
    saw_mono = False
    for _ in range(12):
        _, clean_crop, _, _ = ds[0]
        if (clean_crop[0] - clean_crop[1]).abs().max().item() < 1e-6:
            saw_mono = True
            break
    assert saw_mono
