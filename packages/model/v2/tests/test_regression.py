import pytest
import torch
from model.v2 import regression
from model.v2.benchmark import scores
from model.v2.diagnostics import clean_scores, passage_scores


def test_windows_and_stereo_collapse():
    ref = torch.full((2, 44100 + 2000), 0.2)
    ref[1].neg_()
    ref[:, 44100:] *= 0.01
    mp3 = ref.clone()
    mp3[:, :44100] *= 0.9
    recon = ref.clone()
    recon[:, 44100:] = 0
    row = passage_scores(torch.stack((ref, mp3, recon)))
    assert row["quiet_regressions"] == 1 and row["loud_regressions"] == 0
    assert row["worst_second"] == 1 and "middle_delta_db" not in row
    collapsed = passage_scores(torch.stack((ref, ref, torch.zeros_like(ref))))
    assert collapsed["side_error_delta_db"] < 0
    assert clean_scores(ref, ref)["snr_db"] > 50
    assert clean_scores(ref, recon)["max_abs_change"] > 0


def test_band_error_and_overshoot():
    time = torch.arange(44100, dtype=torch.float64) / 44100
    high = torch.sin(2 * torch.pi * 21000 * time).float().repeat(2, 1)
    low = torch.sin(2 * torch.pi * 1200 * time).float().repeat(2, 1)
    ref = low + 0.01 * high
    row = scores(ref, 0.8 * low + 0.01 * high, low + 0.1 * high)
    assert row["band_0_4000_delta_db"] > 0
    assert row["band_19500_22000_delta_db"] < 0
    assert row["hf19_5_recon"] > 15


def example(delta):
    return {
        "si_sdr_delta": delta,
        "lsd_delta": -1,
        "snr_0_16_delta": 0.01,
        "spec_sim_delta": 0,
        "hf16_mp3": -5,
        "hf16_recon": 6,
        "hf19_5_mp3": -6,
        "hf19_5_recon": -2,
    }


def test_regression_not_hidden_by_mean():
    results = {"320": {"a": example(1), "b": example(-0.1)}}
    report = regression.report(results)["320"]
    assert report["si_sdr"]["mean"] > 0
    assert report["si_sdr"]["regressions"] == {"b": -0.1}
    assert report["hf16"]["mean"] == -1 and report["lsd"]["mean"] == 1
    updated = {"320": {"a": dict(example(1), quiet_delta_db=1), "b": example(-0.1)}}
    with pytest.raises(ValueError, match="Different metrics"):
        regression.report(updated, results)
    assert (
        "quiet_delta_db" not in regression.report(updated, results, legacy=True)["320"]
    )
    with pytest.raises(ValueError, match="Different tracks"):
        regression.report(results, {"320": {"a": example(0)}})


def test_compare_mlflow_runs(tmp_path, monkeypatch):
    mlflow = pytest.importorskip("mlflow")
    monkeypatch.chdir(tmp_path)
    previous = mlflow.get_tracking_uri()
    try:
        mlflow.set_tracking_uri(f"sqlite:///{tmp_path}/runs.db")
        exp = mlflow.create_experiment("test", artifact_location=tmp_path.as_uri())
        tags = {"corpus": "moisesdb", "scope": "full-song"}
        results = {"128": {"song": example(0.1)}}
        hashes = {"song-128.mp3": "same", "song.flac": "original"}
        with mlflow.start_run(experiment_id=exp, tags=tags) as old:
            mlflow.log_params({"sample_rate": 44100, "n_fft": 2048, "stft_hop": 512})
            mlflow.log_dict(
                {"lossy/128/song.mp3": "same", "lossless/song.flac": "original"},
                "input_sha256.json",
            )
            mlflow.log_dict({"128": {"song": example(0.2)}}, "results.json")
        monkeypatch.setitem(regression.BASELINES, "moisesdb", old.info.run_id)
        with mlflow.start_run(experiment_id=exp) as new:
            regression.log_comparisons("moisesdb", results, hashes, ())
            assert (
                mlflow.get_run(new.info.run_id).data.metrics[
                    f"vs_{old.info.run_id}_128_si_sdr_worse"
                ]
                == 1
            )
            with pytest.raises(ValueError, match="hashes"):
                regression.log_comparisons(
                    "moisesdb", results, {"song.flac": "wrong"}, ()
                )
            with pytest.raises(ValueError, match="protocol"):
                regression.log_comparisons(
                    "moisesdb", results, hashes, (new.info.run_id,)
                )
            mlflow.MlflowClient().log_param(old.info.run_id, "metric_protocol", "other")
            with pytest.raises(ValueError, match="protocol"):
                regression.log_comparisons("moisesdb", results, hashes, ())
    finally:
        mlflow.set_tracking_uri(previous)


def test_conformer_adapter(tmp_path, monkeypatch):
    import os
    from pathlib import Path

    from click.testing import CliRunner
    from model import v2
    from model.v2 import benchmark
    from safetensors.torch import save_file

    mlflow = pytest.importorskip("mlflow")
    directory = Path(
        os.environ.get("V2_CONFORMER_DIR", Path(benchmark.__file__).parent)
    ).resolve()
    if not (directory / "infer.py").is_file():
        pytest.skip("Parallel Conformer checkout unavailable")
    monkeypatch.setattr(v2, "__path__", [*v2.__path__, str(directory)])
    from model.v2.band_split import (
        BandSplitConformerConfig,
        BandSplitConformerGenerator,
    )

    cfg = BandSplitConformerConfig(
        dim=12, heads=2, depth=1, band_widths=(512, 513), num_frames=16
    )
    cfg.save(tmp_path / "config.json")
    save_file(
        BandSplitConformerGenerator(cfg).state_dict(),
        tmp_path / "generator.safetensors",
    )
    previous = mlflow.get_tracking_uri()
    uri = f"sqlite:///{tmp_path}/runs.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    monkeypatch.chdir(tmp_path)
    client = mlflow.MlflowClient(tracking_uri=uri)
    exp = client.create_experiment(
        "audio-reconstruction-gan", artifact_location=tmp_path.as_uri()
    )
    parent = client.create_run(exp)

    def smoke(predict, data, corpus, out, against):
        ref = torch.randn(2, 10001) * 0.1
        for rate in (320, None):
            assert (predict(ref, rate) - ref).abs().max() < 1e-5

    monkeypatch.setattr(benchmark, "evaluate_corpus", smoke)
    try:
        result = CliRunner().invoke(
            benchmark.main,
            [
                "--checkpoint",
                str(tmp_path),
                "--parent-run-id",
                parent.info.run_id,
                "--data",
                str(tmp_path),
                "--corpus",
                "wikimedia",
                "--conformer-dir",
                str(directory),
            ],
        )
        assert result.exit_code == 0, (result.exception, result.output)
    finally:
        mlflow.set_tracking_uri(previous)
