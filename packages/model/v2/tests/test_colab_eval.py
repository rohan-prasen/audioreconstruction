"""Unit tests for packages/model/v2/colab_eval.py (remote bundle + strict protocol separation)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import soundfile as sf
import torch
from model.v2 import colab_eval, regression
from model.v2.band_split import BandSplitConformerConfig, BandSplitConformerGenerator
from model.v2.benchmark import digest
from safetensors.torch import save_file


def _encode_mp3(wav: Path, mp3: Path, args: list[str]) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(wav),
            "-map_metadata",
            "-1",
            "-c:a",
            "libmp3lame",
            *args,
            str(mp3),
        ],
        check=True,
    )


def test_remote_eval_and_mlflow_logging_separates_protocols(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mlflow = pytest.importorskip("mlflow")

    # 1. Tiny Conformer checkpoint (zero-init residual -> clean identity)
    ckpt = tmp_path / "latest-40"
    ckpt.mkdir()
    cfg = BandSplitConformerConfig(
        dim=12, heads=2, depth=1, band_widths=(512, 513), num_frames=16
    )
    cfg.save(ckpt / "config.json")
    gen = BandSplitConformerGenerator(cfg)
    save_file(gen.state_dict(), ckpt / "ema_generator.safetensors")

    # 2. Create 16-second stereo test track in moisesdb layout + CBR/VBR encodes
    data = tmp_path / "data"
    stem = "moises__paletteface__04798708"
    (data / "lossless").mkdir(parents=True)
    vbr_dir = data / "listening_v2" / "vbr_v2_inputs" / "moisesdb"
    vbr_dir.mkdir(parents=True)

    t = torch.arange(16 * 44100, dtype=torch.float32) / 44100.0
    sig = 0.2 * torch.sin(2 * torch.pi * 440.0 * t) + 0.05 * torch.sin(
        2 * torch.pi * 17000.0 * t
    )
    ref_wave = torch.stack([sig, sig * 0.8], dim=0)
    ref_flac = data / "lossless" / f"{stem}.flac"
    sf.write(ref_flac, ref_wave.T.numpy(), 44100, subtype="PCM_16")

    for rate in ("128", "256", "320"):
        (data / "lossy" / rate).mkdir(parents=True)
        _encode_mp3(
            ref_flac, data / "lossy" / rate / f"{stem}.mp3", ["-b:a", f"{rate}k"]
        )
    _encode_mp3(ref_flac, vbr_dir / f"{stem}-v2.mp3", ["-q:a", "2"])

    # 3. Run remote evaluation helper on CPU
    out_dir = tmp_path / "remote_out"
    bundle_path = colab_eval.evaluate_remote_corpus(
        ckpt,
        "moisesdb",
        inputs_dir=data / "lossy",
        lossless_dir=data / "lossless",
        vbr_dir=vbr_dir,
        out_dir=out_dir,
        stems=[stem],
        batch_size=4,
        device="cpu",
    )
    assert bundle_path.is_file()
    bundle = json.loads(bundle_path.read_text())
    assert set(bundle["cbr_results"].keys()) == {"128", "256", "320"}
    assert set(bundle["v2_results"].keys()) == {"128", "v2", "256", "320", "clean"}
    assert (out_dir / "recon_clips" / f"{stem}__128.wav").is_file()
    assert (out_dir / "recon_clips" / f"{stem}__v2.wav").is_file()

    # 4. Seed temporary MLflow server with matching mock baseline run for moisesdb
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    previous = mlflow.get_tracking_uri()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    try:
        mlflow.set_tracking_uri(uri)
        client = mlflow.MlflowClient(tracking_uri=uri)
        exp_id = client.create_experiment(
            "audio-reconstruction-gan", artifact_location=tmp_path.as_uri()
        )
        parent = client.create_run(exp_id)
        with mlflow.start_run(
            experiment_id=exp_id,
            tags={"corpus": "moisesdb", "scope": "full-song"},
        ) as base_run:
            mlflow.log_params({"sample_rate": 44100, "n_fft": 2048, "stft_hop": 512})
            base_hashes = {
                f"lossless/{stem}.flac": digest(ref_flac),
                **{
                    f"lossy/{r}/{stem}.mp3": digest(data / "lossy" / r / f"{stem}.mp3")
                    for r in ("128", "256", "320")
                },
            }
            mlflow.log_dict(base_hashes, "input_sha256.json")
            mlflow.log_dict(bundle["cbr_results"], "results.json")
        monkeypatch.setitem(regression.BASELINES, "moisesdb", base_run.info.run_id)

        cbr_run_id, v2_run_id = colab_eval.log_remote_bundle(
            bundle_path,
            out_dir / "recon_clips",
            local_checkpoint=ckpt,
            data=data,
            parent_run_id=parent.info.run_id,
            vbr_dir=vbr_dir,
            colab_session="test-session",
            tracking_uri=uri,
        )

        # Verify strict separation of protocols, regression logging, and blind FLAC kits
        cbr_run = client.get_run(cbr_run_id)
        v2_run = client.get_run(v2_run_id)
        assert cbr_run.data.params["metric_protocol"] == regression.PROTOCOL
        assert v2_run.data.params["metric_protocol"] == colab_eval.V2QUAL_PROTOCOL
        assert cbr_run.data.tags["scope"] == "full-song"
        assert v2_run.data.tags["scope"] == "full-song-v2qual"
        assert f"vs_{base_run.info.run_id}_128_si_sdr_delta" in cbr_run.data.metrics
        assert "lsd80_closed_pct_v2" in v2_run.data.metrics
        assert not any(k.startswith("vs_") for k in v2_run.data.metrics)

        assert (data / "listening_v2" / cbr_run_id / "answer_key.json").is_file()
        assert (
            data / "listening_v2" / cbr_run_id / "clips" / stem / "128" / "A.flac"
        ).is_file()
        assert (data / "listening_v2_blind" / v2_run_id / "answer_key.json").is_file()
        assert (
            data
            / "listening_v2_blind"
            / v2_run_id
            / "clips"
            / stem
            / "v2"
            / "clip_a.flac"
        ).is_file()

        # Tampering with an input hash must be refused
        tampered = json.loads(bundle_path.read_text())
        tampered["cbr_hashes"][f"{stem}-128.mp3"] = "0" * 64
        bad_bundle = tmp_path / "bad_bundle.json"
        bad_bundle.write_text(json.dumps(tampered))
        with pytest.raises(ValueError, match="SHA-256"):
            colab_eval.log_remote_bundle(
                bad_bundle,
                out_dir / "recon_clips",
                local_checkpoint=ckpt,
                data=data,
                parent_run_id=parent.info.run_id,
                vbr_dir=vbr_dir,
                tracking_uri=uri,
            )
    finally:
        mlflow.set_tracking_uri(previous)
