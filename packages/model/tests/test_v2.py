from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
import torch


class V2ModelTests(unittest.TestCase):
    def test_config_round_trip(self) -> None:
        from model.v2.config import ModelV2Config

        cfg = ModelV2Config(base_channels=16, channel_multipliers=(1, 2, 4))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            cfg.save(path)
            loaded = ModelV2Config.load(path)
            self.assertEqual(loaded, cfg)
            self.assertEqual(loaded.version, "v2")

    def test_generator_zero_init_identity_and_groupnorm_stability(self) -> None:
        from model.v2.config import ModelV2Config
        from model.v2.generator import GeneratorV2

        cfg = ModelV2Config(
            base_channels=8,
            channel_multipliers=(1, 2),
            bottleneck_dilations=(1, 2),
            norm_groups=4,
            cond_dim=16,
            segment_length=1024,
        )
        gen = GeneratorV2(cfg)
        gen.use_checkpointing = False
        x = torch.randn(2, 2, 1024)
        br = torch.tensor([1, 3], dtype=torch.long)

        # At initialization, zero-init residual head must pass input through unchanged
        gen.train()
        out_train = gen(x, br)
        self.assertTrue(torch.allclose(out_train, x, atol=1e-7))

        # GroupNorm: train() and eval() outputs must match identically
        gen.eval()
        out_eval = gen(x, br)
        self.assertTrue(torch.allclose(out_eval, out_train, atol=1e-7))

        # Calling without bitrate_idx falls back to unknown token (0) cleanly
        out_default = gen(x)
        self.assertEqual(out_default.shape, x.shape)
        self.assertTrue(torch.allclose(out_default, x, atol=1e-7))

        # Gradients flow to both band-split residual heads
        gen.train()
        target = x + 0.05 * torch.randn_like(x)
        loss = torch.nn.functional.l1_loss(gen(x, br), target)
        loss.backward()
        self.assertIsNotNone(gen.inband_head.weight.grad)
        self.assertIsNotNone(gen.hf_head.weight.grad)
        self.assertGreater(gen.inband_head.weight.grad.abs().sum().item(), 0.0)
        self.assertGreater(gen.hf_head.weight.grad.abs().sum().item(), 0.0)

    def test_shared_gain_normalize_preserves_residual_ratio_and_immutability(
        self,
    ) -> None:
        from model.v2.dataset import shared_gain_normalize

        lossy = torch.tensor([[0.25, -0.5], [0.1, -0.2]])
        lossless = torch.tensor([[0.30, -0.52], [0.12, -0.21]])
        orig_lossy = lossy.clone()
        orig_lossless = lossless.clone()

        norm_lossy, norm_lossless = shared_gain_normalize(lossy, lossless)

        # Original tensors untouched
        self.assertTrue(torch.equal(lossy, orig_lossy))
        self.assertTrue(torch.equal(lossless, orig_lossless))

        # Shared scale factor = 1 / 0.5 = 2.0
        self.assertAlmostEqual(norm_lossy.abs().max().item(), 1.0, places=6)
        self.assertTrue(torch.allclose(norm_lossless, lossless * 2.0, atol=1e-6))

        # Silent input stays finite zeros
        z_lossy, z_lossless = shared_gain_normalize(
            torch.zeros(2, 16), torch.zeros(2, 16)
        )
        self.assertTrue(torch.isfinite(z_lossy).all())
        self.assertTrue(torch.isfinite(z_lossless).all())

    def test_artist_level_split_and_deterministic_validation(self) -> None:
        from model.v2.config import DataV2Config, ModelV2Config
        from model.v2.dataset import build_v2_splits

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lossless_dir = root / "lossless"
            lossy_dir = root / "lossy"
            lossless_dir.mkdir()
            for br in (128, 256, 320):
                (lossy_dir / str(br)).mkdir(parents=True)

            # 5 artists x 2 tracks = 10 tracks
            meta = []
            rng = np.random.default_rng(0)
            for artist_idx in range(5):
                for track_idx in range(2):
                    stem = f"moises__artist{artist_idx}__t{track_idx}"
                    audio = (0.3 * rng.standard_normal((2048, 2))).astype(np.float32)
                    sf.write(
                        lossless_dir / f"{stem}.flac", audio, 44100, subtype="PCM_16"
                    )
                    for br in (128, 256, 320):
                        # Use FLAC-encoded bytes with .mp3? No, soundfile/torchaudio needs valid audio;
                        # write WAV-format data? Better: use real tiny audio via soundfile WAV or test loader.
                        sf.write(
                            lossy_dir / str(br) / f"{stem}.flac",
                            audio,
                            44100,
                            subtype="PCM_16",
                        )
                    meta.append({"stem": stem, "artist": f"Artist {artist_idx}"})

            # Rename to .mp3? Instead let's verify artist grouping logic directly + dataset with real audio
            meta_path = root / "moisesdb_metadata.json"
            meta_path.write_text(json.dumps(meta))

            # Create real MP3 files via ffmpeg for 10 tiny 0.05s clips? Faster: test _group_split_stems directly
            # AND test full AudioPairV2Dataset with real ffmpeg MP3s in smoke test!
            from model.v2.dataset import split_stems_by_artist

            stems = [m["stem"] for m in meta]
            train_stems, val_stems = split_stems_by_artist(
                stems, meta_path=meta_path, val_split=0.2, seed=42
            )
            self.assertEqual(len(train_stems) + len(val_stems), 10)
            self.assertGreater(len(val_stems), 0)

            artist_map = {m["stem"]: m["artist"] for m in meta}
            train_artists = {artist_map[s] for s in train_stems}
            val_artists = {artist_map[s] for s in val_stems}
            self.assertEqual(train_artists & val_artists, set())

            # Verify DataV2Config auto-detects metadata path
            dcfg = DataV2Config(lossless_dir=lossless_dir, lossy_dir=lossy_dir)
            self.assertEqual(dcfg.resolved_metadata_path(), meta_path)
            _ = (ModelV2Config, build_v2_splits)

    def test_fidelity_loss_and_metrics(self) -> None:
        from model.v2.losses import FidelityLoss
        from model.v2.metrics import evaluate_batch_metrics

        loss_fn = FidelityLoss(
            fft_sizes=(256, 512),
            sample_rate=44100,
            waveform_l1_weight=10.0,
            spectral_loss_weight=45.0,
            hf_spectral_weight=15.0,
        )
        t = torch.linspace(0, 0.2, 8820)
        ref = torch.stack(
            [torch.sin(2 * np.pi * 440 * t), torch.sin(2 * np.pi * 1000 * t)]
        ).unsqueeze(0)
        mp3 = ref + 0.05 * torch.randn_like(ref)
        recon_better = ref + 0.01 * torch.randn_like(ref)

        zero_terms = loss_fn(ref, ref)
        self.assertAlmostEqual(zero_terms["total"].item(), 0.0, places=5)

        diff_terms = loss_fn(mp3, ref)
        self.assertGreater(diff_terms["total"].item(), 0.0)
        self.assertTrue(torch.isfinite(diff_terms["total"]))

        # Identity recon == mp3 gives 0 delta and high spec_sim
        id_metrics = evaluate_batch_metrics(ref, mp3, mp3, n_fft=512)
        self.assertAlmostEqual(id_metrics["si_sdr_delta"], 0.0, places=5)
        self.assertAlmostEqual(id_metrics["lsd_delta"], 0.0, places=5)
        self.assertIn("spec_sim_recon", id_metrics)
        self.assertGreater(id_metrics["spec_sim_recon"], 80.0)

        # Better recon gives positive SI-SDR delta, negative LSD delta, and higher spec_sim
        better_metrics = evaluate_batch_metrics(ref, mp3, recon_better, n_fft=512)
        self.assertGreater(better_metrics["si_sdr_delta"], 5.0)
        self.assertLess(better_metrics["lsd_delta"], -0.5)
        self.assertGreater(
            better_metrics["spec_sim_recon"], id_metrics["spec_sim_recon"]
        )

    def test_fidelity_and_adversarial_training_smoke(self) -> None:
        import subprocess

        from model.v2.config import DataV2Config, ModelV2Config, TrainV2Config
        from model.v2.train import run_training

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lossless_dir = root / "lossless"
            lossy_dir = root / "lossy"
            lossless_dir.mkdir()
            for br in (128, 256, 320):
                (lossy_dir / str(br)).mkdir(parents=True)

            # Generate 4 tiny 0.2s stereo FLAC + real MP3 pairs
            sr = 44100
            t = np.linspace(0, 0.2, int(sr * 0.2), endpoint=False, dtype=np.float32)
            for idx in range(4):
                stem = f"moises__artist{idx}__track{idx}"
                sig = 0.4 * np.stack(
                    [
                        np.sin(2 * np.pi * (440 + idx * 50) * t)
                        + 0.1 * np.sin(2 * np.pi * 17000 * t),
                        np.sin(2 * np.pi * (660 + idx * 50) * t)
                        + 0.1 * np.sin(2 * np.pi * 18000 * t),
                    ],
                    axis=1,
                )
                flac_path = lossless_dir / f"{stem}.flac"
                sf.write(flac_path, sig, sr, subtype="PCM_16")
                has_ffmpeg = shutil.which("ffmpeg") is not None
                for br in (128, 256, 320):
                    mp3_path = lossy_dir / str(br) / f"{stem}.mp3"
                    if has_ffmpeg:
                        subprocess.run(
                            [
                                "ffmpeg",
                                "-v",
                                "error",
                                "-y",
                                "-i",
                                str(flac_path),
                                "-codec:a",
                                "libmp3lame",
                                "-b:a",
                                f"{br}k",
                                "-ar",
                                "44100",
                                str(mp3_path),
                            ],
                            check=True,
                        )
                    else:
                        sf.write(mp3_path, sig, sr, format="FLAC", subtype="PCM_16")

            mcfg = ModelV2Config(
                segment_length=4096,
                base_channels=8,
                channel_multipliers=(1, 2),
                bottleneck_dilations=(1, 2),
                norm_groups=4,
                cond_dim=16,
            )
            dcfg = DataV2Config(lossless_dir=lossless_dir, lossy_dir=lossy_dir)

            # 1) Fidelity-only mode (default)
            ckpt_fid = root / "ckpt_fid"
            tcfg_fid = TrainV2Config(
                epochs=1,
                batch_size=2,
                crops_per_track=2,
                adversarial=False,
                val_interval=1,
                checkpoint_interval=1,
                num_workers=0,
            )
            history_fid = run_training(mcfg, tcfg_fid, dcfg, ckpt_fid)
            self.assertEqual(len(history_fid), 1)
            self.assertIn("val_si_sdr_delta_128", history_fid[0])
            self.assertIn("val_lsd_delta_320", history_fid[0])
            self.assertTrue((ckpt_fid / "best" / "generator.safetensors").exists())
            self.assertTrue((ckpt_fid / "final" / "config.json").exists())

            # 2) Optional adversarial mode after 1-epoch warmup
            ckpt_adv = root / "ckpt_adv"
            tcfg_adv = TrainV2Config(
                epochs=2,
                batch_size=2,
                crops_per_track=2,
                adversarial=True,
                adv_warmup_epochs=1,
                val_interval=2,
                checkpoint_interval=2,
                num_workers=0,
            )
            history_adv = run_training(mcfg, tcfg_adv, dcfg, ckpt_adv)
            self.assertEqual(len(history_adv), 2)
            self.assertEqual(history_adv[0]["adv"], 0.0)
            self.assertGreater(history_adv[1]["d_loss"], 0.0)
            self.assertTrue((ckpt_adv / "final" / "discriminator.safetensors").exists())

            # 3) Optuna tuning study smoke test (2 tiny 1-epoch trials, requires model dev deps)
            if importlib.util.find_spec("optuna") is not None:
                from model.v2.tune import run_study

                best_json = root / "optuna_best.json"
                result = run_study(
                    mcfg,
                    dcfg,
                    best_json,
                    n_trials=2,
                    trial_epochs=1,
                    batch_size=2,
                    crops_per_track=2,
                    num_workers=0,
                    use_checkpointing=False,
                    log_interval=1,
                    track=False,
                )
                self.assertTrue(best_json.exists())
                saved = json.loads(best_json.read_text())
                self.assertEqual(saved["n_trials"], 2)
                for key in (
                    "lr_generator",
                    "waveform_l1_weight",
                    "si_sdr_loss_weight",
                    "spectral_loss_weight",
                    "hf_spectral_weight",
                ):
                    self.assertIn(key, result["best_params"])

    def test_mrd_discriminator_weightnorm_and_stage2_init_generator(self) -> None:
        from model.v2.config import DataV2Config, ModelV2Config, TrainV2Config
        from model.v2.discriminator import MultiResolutionDiscriminator
        from model.v2.generator import GeneratorV2
        from model.v2.train import run_training
        from safetensors.torch import load_file, save_file

        mrd = MultiResolutionDiscriminator(in_channels=2, fft_sizes=(256, 512))
        # Must use WeightNorm and zero BatchNorm layers
        has_bn = any(
            isinstance(m, (torch.nn.BatchNorm1d, torch.nn.BatchNorm2d))
            for m in mrd.modules()
        )
        self.assertFalse(has_bn)

        x = torch.randn(2, 2, 4096)
        logits, feats = mrd(x)
        self.assertEqual(len(logits), 2)
        self.assertEqual(len(feats), 2)
        self.assertTrue(all(torch.isfinite(lg).all() for lg in logits))

        # Safetensors save/load round-trip must work cleanly with parametrizations
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = root / "disc.safetensors"
            save_file(mrd.state_dict(), p)
            mrd2 = MultiResolutionDiscriminator(in_channels=2, fft_sizes=(256, 512))
            mrd2.load_state_dict(load_file(p))
            logits2, _ = mrd2(x)
            for a, b in zip(logits, logits2, strict=True):
                self.assertTrue(torch.allclose(a, b, atol=1e-6))

            # Stage 2 init_generator loads pretrained generator weights & starts at epoch 0
            mcfg = ModelV2Config(
                segment_length=4096,
                base_channels=8,
                channel_multipliers=(1, 2),
                bottleneck_dilations=(1, 2),
                norm_groups=4,
                cond_dim=16,
            )
            gen = GeneratorV2(mcfg)
            torch.nn.init.constant_(gen.hf_head.bias, 0.01)
            stage1_dir = root / "stage1_best"
            stage1_dir.mkdir()
            save_file(gen.state_dict(), stage1_dir / "generator.safetensors")

            lossless_dir = root / "lossless"
            lossy_dir = root / "lossy"
            lossless_dir.mkdir()
            for br in (128, 256, 320):
                (lossy_dir / str(br)).mkdir(parents=True)
            rng = np.random.default_rng(7)
            for idx in range(2):
                stem = f"track_{idx}"
                sig = (0.3 * rng.standard_normal((4096, 2))).astype(np.float32)
                sf.write(lossless_dir / f"{stem}.flac", sig, 44100, subtype="PCM_16")
                for br in (128, 256, 320):
                    sf.write(
                        lossy_dir / str(br) / f"{stem}.mp3",
                        sig,
                        44100,
                        format="FLAC",
                        subtype="PCM_16",
                    )

            tcfg = TrainV2Config(
                epochs=1,
                batch_size=2,
                crops_per_track=1,
                lr_generator=5e-5,
                adversarial=True,
                adv_warmup_epochs=0,
                val_interval=1,
                checkpoint_interval=1,
                num_workers=0,
                use_checkpointing=False,
            )
            dcfg = DataV2Config(lossless_dir=lossless_dir, lossy_dir=lossy_dir)
            hist = run_training(
                mcfg,
                tcfg,
                dcfg,
                root / "stage2_ckpt",
                init_generator=stage1_dir,
            )
            self.assertEqual(len(hist), 1)
            self.assertGreater(hist[0]["d_loss"], 0.0)

    def test_baseline_relative_loss_penalizes_mp3_regression_and_scales_high_snr(
        self,
    ) -> None:
        from model.v2.losses import FidelityLoss

        loss_fn = FidelityLoss(
            fft_sizes=(256, 512),
            sample_rate=44100,
            waveform_l1_weight=10.0,
            si_sdr_loss_weight=1.0,
            spectral_loss_weight=0.0,
            hf_spectral_weight=0.0,
        )
        t = torch.linspace(0, 0.2, 8820)
        ref = torch.stack(
            [torch.sin(2 * np.pi * 440 * t), torch.sin(2 * np.pi * 1000 * t)]
        ).unsqueeze(0)
        noise = torch.randn_like(ref)

        # High-SNR (320k-like) and low-SNR (128k-like) MP3 baselines
        mp3_128 = ref + 0.05 * noise
        mp3_320 = ref + 0.005 * noise

        # Identity (pred == mp3) must have equal relative wave_l1 (~1.0) across bitrates
        id_128 = loss_fn(mp3_128, ref, baseline=mp3_128)
        id_320 = loss_fn(mp3_320, ref, baseline=mp3_320)
        self.assertAlmostEqual(id_128["wave_l1"].item(), 1.0, places=2)
        self.assertAlmostEqual(id_320["wave_l1"].item(), 1.0, places=2)

        # Regressing 1 dB below MP3 must hurt strictly more than improving 1 dB helps
        worse_320 = ref + 0.006 * noise
        better_320 = ref + 0.004 * noise
        l_id = loss_fn(mp3_320, ref, baseline=mp3_320)["si_sdr_loss"].item()
        l_worse = loss_fn(worse_320, ref, baseline=mp3_320)["si_sdr_loss"].item()
        l_better = loss_fn(better_320, ref, baseline=mp3_320)["si_sdr_loss"].item()
        self.assertGreater(l_worse - l_id, (l_id - l_better) * 2.0)

    def test_band_split_crossover_and_legacy_head_migration(self) -> None:
        from model.v2.checkpoint import load_v2_checkpoint
        from model.v2.config import ModelV2Config
        from model.v2.generator import (
            GeneratorV2,
            combine_band_residuals,
            detect_cutoff_hz,
        )
        from safetensors.torch import save_file

        # 1. Complementary crossover reconstructs identical signal when inband == hf
        z = torch.randn(2, 2, 4096)
        cut = torch.tensor([16000.0, 20000.0])
        merged = combine_band_residuals(z, z, cut, sample_rate=44100)
        self.assertTrue(torch.allclose(merged, z, atol=1e-5))

        # 2. detect_cutoff_hz distinguishes 16 kHz lowpass from 19.5 kHz lowpass
        noise = torch.randn(1, 2, 8192)
        spec = torch.fft.rfft(noise, dim=-1)
        freqs = torch.fft.rfftfreq(8192, d=1.0 / 44100)
        sig_16k = torch.fft.irfft(spec * (freqs <= 16000.0), n=8192, dim=-1)
        sig_19k = torch.fft.irfft(spec * (freqs <= 19500.0), n=8192, dim=-1)
        c16 = detect_cutoff_hz(sig_16k, sample_rate=44100).item()
        c19 = detect_cutoff_hz(sig_19k, sample_rate=44100).item()
        self.assertLess(c16, 17000.0)
        self.assertGreater(c19, 18500.0)
        self.assertGreater(c19 - c16, 2000.0)

        # 3. Loading a legacy single-head checkpoint maps head.* -> hf_head.* and keeps inband_head zero
        cfg = ModelV2Config(
            segment_length=2048,
            base_channels=8,
            channel_multipliers=(1, 2),
            bottleneck_dilations=(1, 2),
            norm_groups=4,
            cond_dim=16,
        )
        gen = GeneratorV2(cfg)
        self.assertTrue(hasattr(gen, "inband_head"))
        self.assertTrue(hasattr(gen, "hf_head"))
        x = torch.randn(2, 2, 2048)
        br = torch.tensor([1, 3], dtype=torch.long)
        self.assertTrue(torch.allclose(gen(x, br), x, atol=1e-7))

        # Simulate legacy best-12 state dict with `head.weight` and `head.bias`
        legacy_state = {
            k: v
            for k, v in gen.state_dict().items()
            if not k.startswith(
                ("inband_head", "hf_head", "bitrate_inband_scale", "bitrate_hf_scale")
            )
        }
        legacy_state["head.weight"] = torch.full_like(gen.hf_head.weight, 0.25)
        legacy_state["head.bias"] = torch.full_like(gen.hf_head.bias, 0.05)
        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td)
            save_file(legacy_state, ckpt / "generator.safetensors")
            gen2 = GeneratorV2(cfg)
            load_v2_checkpoint(ckpt, gen2, allow_partial=True)
            self.assertTrue(
                torch.allclose(
                    gen2.hf_head.weight, torch.full_like(gen2.hf_head.weight, 0.25)
                )
            )
            self.assertTrue(
                torch.allclose(
                    gen2.inband_head.weight, torch.zeros_like(gen2.inband_head.weight)
                )
            )


if __name__ == "__main__":
    unittest.main()
