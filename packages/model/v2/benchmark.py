"""Score complete songs against the decoded MP3 and log each corpus separately."""

import hashlib
import json
import math
import os
import secrets
import subprocess
import traceback
from collections.abc import Callable
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import click
import soundfile as sf
import torch
from mutagen.mp3 import MP3, BitrateMode

from model.v2.dataset import load_audio_segment, split_stems_by_artist
from model.v2.diagnostics import BANDS, clean_scores, passage_scores
from model.v2.evaluate import load_generator, reconstruct, resolve_bitrate
from model.v2.metrics import si_sdr_db
from model.v2.regression import PROTOCOL, log_comparisons

os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

LISTEN = (
    "moises__paletteface__04798708",
    "moises__sunny_side_up__1921a83e",
    "moises__strugzy__4999a0bf",
)


def scores(
    ref: torch.Tensor, mp3: torch.Tensor, recon: torch.Tensor
) -> dict[str, float]:
    """Accumulate whole-song STFT statistics in bounded groups of frames."""
    waves = torch.stack([ref, mp3, recon])
    if waves.ndim != 3 or waves.size(1) != 2 or not torch.isfinite(waves).all():
        raise ValueError("Expected aligned finite stereo waveforms")
    errors = torch.zeros(len(BANDS), 2, dtype=torch.float64)

    n, hop = 2048, 512
    frames = torch.nn.functional.pad(waves, (n // 2, n // 2), mode="reflect").unfold(
        -1, n, hop
    )
    window = torch.hann_window(n)
    freq = torch.fft.rfftfreq(n, 1 / 44100)
    bands = [
        (freq >= low) & (freq < high) for low, high in [(16000, 20000), (19500, 22000)]
    ]
    energy = torch.zeros(3, 2, dtype=torch.float64)
    power = torch.zeros(3, dtype=torch.float64)
    dot, lsd, noise = torch.zeros(3, 2, dtype=torch.float64)
    signal = 0.0
    for block in frames.split(512, dim=2):
        stft = torch.fft.rfft(block * window)
        diff = (stft[1:] - stft[0]).abs().square()
        for j, (lo, hi) in enumerate(BANDS):
            errors[j] += diff[..., (freq >= lo) & (freq < hi)].sum((1, 2, 3))
        mag = stft.abs()
        db = 20 * torch.log10(mag + 1e-8)
        lsd += ((db[1:] - db[0]).square().mean(-1) + 1e-8).sqrt().sum((1, 2))
        dot += (mag[1:] * mag[0]).sum((1, 2, 3))
        power += mag.square().sum((1, 2, 3))
        for i, mask in enumerate(bands):
            energy[:, i] += mag[..., mask].square().sum((1, 2, 3))
        low = stft[..., freq < 16000]
        signal += low[0].abs().square().sum().item()
        noise += (low[1:] - low[0]).abs().square().sum((1, 2, 3))
    result = passage_scores(waves)
    for (lo, hi), (before, after) in zip(BANDS, errors.tolist(), strict=True):
        result[f"band_{lo}_{hi}_delta_db"] = 10 * math.log10(
            (before + 1e-8) / (after + 1e-8)
        )
    for i, label in enumerate(("mp3", "recon")):
        result["si_sdr_" + label] = si_sdr_db(waves[:1], waves[i + 1 : i + 2]).item()
        result["lsd_" + label] = lsd[i].item() / (frames.size(1) * frames.size(2))
        result["spec_sim_" + label] = (
            100 * dot[i] / ((power[i + 1] * power[0]).sqrt() + 1e-8)
        ).item()
        result["snr_0_16_" + label] = (
            10 * torch.log10((signal + 1e-8) / (noise[i] + 1e-8))
        ).item()
        for j, band in enumerate(("hf16", "hf19_5")):
            result[band + "_" + label] = (
                10 * torch.log10((energy[i + 1, j] + 1e-8) / (energy[0, j] + 1e-8))
            ).item()
    for key in ("si_sdr", "lsd", "spec_sim", "snr_0_16", "hf16", "hf19_5"):
        result[key + "_delta"] = result[key + "_recon"] - result[key + "_mp3"]
    return result


def summarize(rows: list[dict[str, float]], rate: int) -> dict[str, float]:
    common = set.intersection(*(set(row) for row in rows))
    summary = {k: mean(row[k] for row in rows) for k in common if k != "worst_second"}
    for level in ("quiet", "middle", "loud"):
        windows = sum(row.get(level + "_windows", 0) for row in rows)
        if windows:
            summary[level + "_regression_pct"] = (
                100 * sum(row.get(level + "_regressions", 0) for row in rows) / windows
            )
            summary[level + "_delta_db"] = mean(
                row[level + "_delta_db"] for row in rows if row[level + "_windows"]
            )
    for band in ("hf16", "hf19_5"):
        summary[band + "_overshoot_count"] = sum(
            row[band + "_recon"] > 2 for row in rows
        )
    for key in ("lsd", "hf16", "hf19_5"):
        baseline = sum(abs(row[key + "_mp3"]) for row in rows)
        error = sum(abs(row[key + "_recon"]) for row in rows)
        summary[key + "_closed_pct"] = 100 * (1 - error / baseline) if baseline else 0.0
    summary["passes"] = int(
        summary["si_sdr_delta"] > 0
        and summary["lsd_closed_pct"] >= 50
        and summary["spec_sim_recon"] > 99
        and summary["spec_sim_delta"] > 0
        and summary["hf19_5_closed_pct"] >= 50
        and (rate != 128 or summary["hf16_closed_pct"] >= 50)
    )
    return summary


def listening_kit(folder: Path, waves: tuple[torch.Tensor, ...]) -> dict[str, str]:
    folder.mkdir(parents=True, exist_ok=False)
    length = 15 * 44100
    start = (waves[0].size(-1) - length) // 2
    clips = torch.stack([w[:, start : start + length] for w in waves])
    rms = clips.square().mean((1, 2), keepdim=True).sqrt()
    if start < 0 or not torch.isfinite(rms).all() or rms.min() <= 1e-6:
        raise ValueError("Missing or silent listening excerpt")
    clips *= rms.min() / rms
    clips /= max(1.0, clips.abs().max().item() / 0.99)
    labels = ["original", "mp3", "reconstruction"]
    order = [0, 1, 2]
    secrets.SystemRandom().shuffle(order)
    answers = {}
    for slot, i in zip("ABC", order, strict=True):
        clip = clips[i]
        answers[slot] = labels[i]
        sf.write(folder / (slot + ".flac"), clip.T.numpy(), 44100, subtype="PCM_24")
    return answers


MANIFEST = Path(__file__).with_name("wikimedia.json")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_wikimedia(root: Path, dest: Path) -> list[str]:
    """Derive fresh full-length pairs from pinned source recordings."""
    sources = json.loads(MANIFEST.read_text())
    ffmpeg = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-i"]
    for source in sources:
        stem = source["id"]
        raw = root / "sources" / source.get("filename", stem + ".flac")
        if digest(raw) != source["sha256"]:
            raise ValueError(f"Source hash mismatch: {raw}")
        wav = dest / f"{stem}.wav"
        subprocess.run(
            [*ffmpeg, raw, "-ar", "44100", "-ac", "2", "-c:a", "pcm_f32le", wav],
            check=True,
        )
        for rate in (128, 256, 320):
            subprocess.run(
                [
                    *ffmpeg,
                    wav,
                    "-map_metadata",
                    "-1",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    f"{rate}k",
                    dest / f"{stem}-{rate}.mp3",
                ],
                check=True,
            )
    return [s["id"] for s in sources]


def validation_stems(data: Path) -> list[str]:
    metadata = data / "moisesdb_metadata.json"
    if not metadata.is_file():
        raise FileNotFoundError(metadata)
    _, stems = split_stems_by_artist(
        sorted(p.stem for p in (data / "lossless").glob("*.flac")),
        meta_path=metadata,
        val_split=0.2,
        seed=42,
    )
    if len(stems) != 48 or not set(LISTEN) <= set(stems):
        raise ValueError("Unexpected validation split")
    return list(LISTEN) + [s for s in stems if s not in LISTEN]


def evaluate_corpus(
    predict: Callable[[torch.Tensor, int | None], torch.Tensor],
    data: Path,
    corpus: str,
    out: Path,
    against: tuple[str, ...],
) -> None:
    import mlflow

    root = out.parent
    ood = corpus == "wikimedia"
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        inputs = Path(tmp)
        if ood:
            mlflow.log_artifact(str(MANIFEST))
            mlflow.log_param(
                "ffmpeg",
                subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[
                    0
                ],
            )
            stems = prepare_wikimedia(root, inputs)
        else:
            stems = validation_stems(data)
        results = {rate: {} for rate in ("128", "256", "320")}
        clean = {}
        answers = {}
        hashes = {}
        for stem in stems:
            reference = (
                inputs / f"{stem}.wav" if ood else data / f"lossless/{stem}.flac"
            )
            hashes[reference.name] = digest(reference)
            ref = load_audio_segment(reference, 0, -1)
            clean[stem] = clean_scores(ref, predict(ref, None))
            for rate, rows in results.items():
                source = (
                    inputs / f"{stem}-{rate}.mp3"
                    if ood
                    else data / f"lossy/{rate}/{stem}.mp3"
                )
                info = MP3(source).info
                audio = load_audio_segment(source, 0, -1)
                if (
                    audio.shape != ref.shape
                    or info.bitrate_mode != BitrateMode.CBR
                    or round(info.bitrate / 1000) != int(rate)
                ):
                    raise ValueError(f"Misaligned or mislabeled input {source}")
                hashes[f"{stem}-{rate}.mp3"] = digest(source)
                recon = predict(audio, int(rate))
                rows[stem] = scores(ref, audio, recon)
                mlflow.log_dict(rows[stem], f"tracks/{stem}-{rate}.json")
                print(stem, rate, rows[stem]["si_sdr_delta"], flush=True)
                if ood or stem in LISTEN:
                    answers[f"{stem}/{rate}"] = listening_kit(
                        out / "clips" / stem / rate, (ref, audio, recon)
                    )
                    pending = out / "answer_key.tmp"
                    with pending.open("x") as key:
                        json.dump(answers, key, sort_keys=True, indent=2)
                    pending.replace(out / "answer_key.json")
    mlflow.log_dict(clean, "clean.json")
    mlflow.log_metrics(
        {
            "clean_min_snr_db": min(x["snr_db"] for x in clean.values()),
            "clean_below_target": sum(x["snr_db"] <= 50 for x in clean.values()),
        }
    )
    mlflow.log_dict(hashes, "input_sha256.json")
    for rate, rows in results.items():
        summary = summarize(list(rows.values()), int(rate))
        mlflow.log_metrics({f"{k}_{rate}": v for k, v in summary.items()})
        print(rate, summary, flush=True)
    mlflow.log_dict(results, "results.json")
    log_comparisons(corpus, results, hashes, against)


@click.command()
@click.option(
    "--checkpoint", type=click.Path(exists=True, path_type=Path), required=True
)
@click.option("--data", type=click.Path(exists=True, path_type=Path), required=True)
@click.option("--corpus", type=click.Choice(["wikimedia", "moisesdb"]), required=True)
@click.option(
    "--against",
    multiple=True,
    help="Additional compatible MLflow evaluation run ID. Repeat for multiple checkpoints.",
)
@click.option(
    "--conformer-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Trusted parallel model/v2 directory containing infer.py, until the redesign is merged.",
)
@click.option(
    "--parent-run-id",
    help="Training run ID for a checkpoint staged outside the MLflow artifact tree.",
)
def main(
    checkpoint: Path,
    data: Path,
    corpus: str,
    against: tuple[str, ...],
    conformer_dir: Path | None,
    parent_run_id: str | None,
) -> None:
    import mlflow

    checkpoint = checkpoint.resolve()
    parent = parent_run_id or checkpoint.parents[2].name
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5051"))
    experiment = mlflow.get_experiment_by_name("audio-reconstruction-gan")
    if mlflow.get_run(parent).info.experiment_id != experiment.experiment_id:
        raise ValueError("Checkpoint must belong to the GAN experiment")
    with mlflow.start_run(
        experiment_id=experiment.experiment_id,
        run_name=f"{checkpoint.name}-{corpus}",
        tags={"mlflow.parentRunId": parent, "corpus": corpus, "scope": "full-song"},
    ) as run:
        try:
            conformer = (
                json.loads((checkpoint / "config.json").read_text()).get("version")
                == "v2-conformer"
            )
            weights = checkpoint / "generator.safetensors"
            if conformer:
                from model import v2

                directory = (conformer_dir or Path(__file__).parent).resolve()
                if not (directory / "infer.py").is_file():
                    raise click.ClickException(
                        "Provide --conformer-dir pointing at the redesign's model/v2 package."
                    )
                v2.__path__.insert(0, str(directory))
                try:
                    from model.v2 import infer
                finally:
                    v2.__path__.pop(0)
                if Path(infer.__file__).resolve().parent != directory:
                    raise click.ClickException(
                        "A different Conformer module is already loaded."
                    )
                model = infer.load_conformer_generator(checkpoint)
                if (checkpoint / "ema_generator.safetensors").is_file():
                    weights = checkpoint / "ema_generator.safetensors"

                def predict(audio, rate):
                    return infer.reconstruct_waveform(model, audio)
            else:
                model = load_generator(checkpoint)

                def predict(audio, rate):
                    if rate is None:
                        rate = resolve_bitrate(Path("clean.flac"), audio, model.cfg)
                    return reconstruct(model, audio, rate)

            if model.cfg.sample_rate != 44100 or model.cfg.in_channels != 2:
                raise ValueError("Regression scoring requires 44.1 kHz stereo")
            out = data / "listening_v2" / run.info.run_id
            print(corpus, run.info.run_id, flush=True)
            mlflow.log_params(
                {
                    "checkpoint": checkpoint.name,
                    "generator_sha256": digest(weights),
                    "metric_protocol": PROTOCOL,
                    "model_version": model.cfg.version,
                    "hop": model.cfg.num_frames // 2 * model.cfg.hop_length
                    if conformer
                    else model.cfg.segment_length // 2,
                    "window": "Hann",
                    "device": str(next(model.parameters()).device),
                    "torch": torch.__version__,
                    "n_fft": 2048,
                    "stft_hop": 512,
                    "gain": "track-level peak" if conformer else "input peak",
                    "sample_rate": 44100,
                }
            )
            mlflow.log_artifact(str(checkpoint / "config.json"))
            evaluate_corpus(predict, data, corpus, out, against)
        except Exception:
            mlflow.log_text(traceback.format_exc(), "error.txt")
            raise


if __name__ == "__main__":
    main()
