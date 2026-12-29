import pytest
import soundfile as sf
import torch
from model.v2.benchmark import listening_kit, scores, summarize
from model.v2.metrics import evaluate_batch_metrics


def test_streamed_metrics_match_training():
    torch.manual_seed(1)
    ref = torch.randn(2, 320123)
    mp3 = ref + 0.1 * torch.randn_like(ref)
    recon = ref + 0.05 * torch.randn_like(ref)
    actual = scores(ref, mp3, recon)
    expected = evaluate_batch_metrics(ref[None], mp3[None], recon[None])
    for key, value in expected.items():
        assert actual[key] == pytest.approx(value, abs=3e-5)
    assert actual["snr_0_16_delta"] == pytest.approx(6, abs=0.1)


def test_gate_penalizes_overshoot_and_checks_each_band():
    row = {
        "si_sdr_delta": 0.01,
        "lsd_mp3": 20,
        "lsd_recon": 8,
        "spec_sim_recon": 99.99,
        "spec_sim_delta": 0.01,
        "hf16_mp3": -10,
        "hf16_recon": 6,
        "hf19_5_mp3": -10,
        "hf19_5_recon": -5,
    }
    assert not summarize([row], 128)["passes"]
    assert summarize([row], 320)["passes"]
    assert not summarize([dict(row, si_sdr_delta=0)], 320)["passes"]
    assert not summarize([row, dict(row, hf19_5_recon=6)], 320)["passes"]


def test_kit_is_level_matched(tmp_path):
    x = torch.rand(2, 16 * 44100)
    key = listening_kit(tmp_path / "kit", [x, 2 * x, 0.3 * x])
    assert set(key) == set("ABC")
    assert set(key.values()) == {"original", "mp3", "reconstruction"}
    assert {p.name for p in (tmp_path / "kit").iterdir()} == {
        "A.flac",
        "B.flac",
        "C.flac",
    }
    clips = [sf.read(path)[0] for path in (tmp_path / "kit").glob("*.flac")]
    assert len(clips) == 3
    for clip in clips:
        assert clip.shape == (15 * 44100, 2)
        assert abs(clip - clips[0]).max() < 2e-7


def test_rejects_modified_recording_even_with_cached_inputs(tmp_path):
    from model.v2.benchmark import prepare_wikimedia

    (tmp_path / "sources").mkdir()
    (tmp_path / "sources/goldberg.flac").write_bytes(b"wrong recording")
    (tmp_path / "inputs").mkdir()
    cached = tmp_path / "inputs/goldberg.wav"
    cached.write_bytes(b"stale")
    with pytest.raises(ValueError, match="hash mismatch"):
        prepare_wikimedia(tmp_path, tmp_path / "inputs")
    assert cached.read_bytes() == b"stale"


def test_failed_run_preserves_parent_and_logs_error(tmp_path, monkeypatch):
    mlflow = pytest.importorskip("mlflow")
    from click.testing import CliRunner
    from model.v2 import benchmark

    monkeypatch.chdir(tmp_path)
    uri = f"sqlite:///{tmp_path}/test.db"
    previous = mlflow.get_tracking_uri()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    try:
        mlflow.set_tracking_uri(uri)
        client = mlflow.MlflowClient()
        exp = client.create_experiment(
            "audio-reconstruction-gan", artifact_location=tmp_path.as_uri()
        )
        parent = client.create_run(exp)
        client.set_terminated(parent.info.run_id, "FAILED")
        path = tmp_path / parent.info.run_id / "artifacts/checkpoints/best-14"
        path.mkdir(parents=True)
        result = CliRunner().invoke(
            benchmark.main,
            [
                "--checkpoint",
                str(path),
                "--data",
                str(tmp_path),
                "--corpus",
                "wikimedia",
            ],
        )
        assert isinstance(result.exception, FileNotFoundError)
        runs = client.search_runs([exp])
        assert len(runs) == 2
        child = next(r for r in runs if r.info.run_id != parent.info.run_id)
        assert child.data.tags["mlflow.parentRunId"] == parent.info.run_id
        assert (
            child.info.status
            == client.get_run(parent.info.run_id).info.status
            == "FAILED"
        )
        assert "config.json" in mlflow.artifacts.load_text(
            f"runs:/{child.info.run_id}/error.txt"
        )
    finally:
        mlflow.set_tracking_uri(previous)
