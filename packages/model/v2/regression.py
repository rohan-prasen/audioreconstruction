"""Compare matched full-song runs without modifying either source run."""

import math
from pathlib import Path
from statistics import mean

BASELINES = {
    "moisesdb": "3aca461a703f4c53914999cc9f00fe0c",
    "wikimedia": "b815e816e124458db5d9504e645ea742",
}
PROTOCOL = "v2-full-song-2048-512-unclamped-v1"


def canonical_inputs(hashes: dict[str, str]) -> dict[str, str]:
    """Older runs stored relative paths. Preserve the bitrate in each MP3 key."""
    inputs = {}
    for path, value in hashes.items():
        p = Path(path)
        if p.name == "moisesdb_metadata.json":
            continue
        key = p.name
        if p.suffix == ".mp3" and p.parent.name.isdigit():
            key = f"{p.stem}-{p.parent.name}.mp3"
        if key in inputs:
            raise ValueError(f"Duplicate input {key}")
        inputs[key] = value
    return inputs


def improvements(row: dict[str, float]) -> dict[str, float]:
    result = {
        "si_sdr": row["si_sdr_delta"],
        "lsd": -row["lsd_delta"],
        "spec_sim": row["spec_sim_delta"],
        "snr_0_16": row["snr_0_16_delta"],
    }
    for band in ("hf16", "hf19_5"):
        result[band] = abs(row[band + "_mp3"]) - abs(row[band + "_recon"])
    for key, value in row.items():
        if key.endswith("_delta_db"):
            result[key] = value
    if not all(math.isfinite(v) for v in result.values()):
        raise ValueError("Nonfinite regression metric")
    return result


def report(
    results: dict, previous: dict | None = None, *, legacy: bool = False
) -> dict:
    """Report deterioration by track, even when the mean is positive."""
    if previous is not None and results.keys() != previous.keys():
        raise ValueError("Different profiles")
    output = {}
    for rate, tracks in results.items():
        if previous is not None and tracks.keys() != previous[rate].keys():
            raise ValueError(f"Different tracks at {rate}")
        changes = {}
        for stem, row in tracks.items():
            current = improvements(row)
            if previous is not None:
                old = improvements(previous[rate][stem])
                if not legacy and current.keys() != old.keys():
                    raise ValueError(f"Different metrics for {stem} at {rate}")
                current = {k: v - old[k] for k, v in current.items() if k in old}
            changes[stem] = current
        metrics = {}
        for key in sorted(set().union(*changes.values())):
            values = {s: d[key] for s, d in changes.items() if key in d}
            metrics[key] = {
                "mean": mean(values.values()),
                "count": len(values),
                "regressions": {s: v for s, v in values.items() if v < 0},
            }
        if previous is None:
            for band in ("hf16", "hf19_5"):
                metrics[band]["overshoot_db"] = {
                    stem: row[band + "_recon"]
                    for stem, row in tracks.items()
                    if row[band + "_recon"] > 2
                }
        output[str(rate)] = metrics
    return output


def log_comparisons(
    corpus: str, results: dict, hashes: dict, against: tuple[str, ...]
) -> None:
    import mlflow

    mlflow.log_dict(report(results), "regressions/vs_input.json")
    for run_id in dict.fromkeys((BASELINES[corpus], *against)):
        run = mlflow.get_run(run_id)
        tags = run.data.tags
        params = run.data.params
        if (
            run.info.status != "FINISHED"
            or tags.get("corpus") != corpus
            or tags.get("scope") != "full-song"
            or (
                params.get(
                    "metric_protocol", PROTOCOL if run_id == BASELINES[corpus] else None
                )
                != PROTOCOL
            )
            or any(
                params.get(k) != v
                for k, v in {
                    "n_fft": "2048",
                    "stft_hop": "512",
                    "sample_rate": "44100",
                }.items()
            )
        ):
            raise ValueError(f"Incompatible evaluation protocol or corpus: {run_id}")
        uri = f"runs:/{run_id}/"
        old_inputs = mlflow.artifacts.load_dict(uri + "input_sha256.json")
        if not hashes or canonical_inputs(old_inputs) != canonical_inputs(hashes):
            raise ValueError(f"Input hashes differ from run {run_id}")
        prior = mlflow.artifacts.load_dict(uri + "results.json")
        comparison = report(results, prior, legacy=run_id == BASELINES[corpus])
        mlflow.log_dict(comparison, f"regressions/vs_{run_id}.json")
        metrics = {}
        for rate, fields in comparison.items():
            for name, field in fields.items():
                prefix = f"vs_{run_id}_{rate}_{name}"
                metrics[prefix + "_delta"] = field["mean"]
                metrics[prefix + "_worse"] = len(field["regressions"])
        mlflow.log_metrics(metrics)
