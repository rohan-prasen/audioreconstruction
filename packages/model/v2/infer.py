"""Track-level full-song inference, graduation benchmark, and blind A/B FLAC kit for v2 Conformer."""

from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory

import click
import numpy as np
import soundfile as sf
import torch
from safetensors.torch import load_file

from model.v2.band_split import BandSplitConformerConfig, BandSplitConformerGenerator
from model.v2.dataset import load_audio_segment, split_stems_by_artist
from model.v2.degradation import VALIDATION_PROFILES
from model.v2.eval_metrics import evaluate_track_metrics, summarize_profile
from model.v2.evaluate import copy_tags
from model.v2.mlflow_sync import DEFAULT_TRACKING_URI, EXPERIMENT_NAME
from model.v2.stft import (
    ms_spec_to_waveform,
    overlap_add_spectrogram,
    track_peak_normalize,
    waveform_to_ms_spec,
)

os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

MANIFEST = Path(__file__).with_name("wikimedia.json")
MOISES_LISTEN_STEMS = (
    "moises__paletteface__04798708",
    "moises__sunny_side_up__1921a83e",
    "moises__strugzy__4999a0bf",
)


def _auto_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def load_conformer_generator(
    checkpoint: Path,
    *,
    prefer_ema: bool = True,
    device: torch.device | str | None = None,
) -> BandSplitConformerGenerator:
    cfg = BandSplitConformerConfig.load(checkpoint / "config.json")
    model = BandSplitConformerGenerator(cfg)
    weights_file = (
        checkpoint / "ema_generator.safetensors"
        if prefer_ema and (checkpoint / "ema_generator.safetensors").is_file()
        else checkpoint / "generator.safetensors"
    )
    model.load_state_dict(load_file(weights_file))
    dev = torch.device(device) if device is not None else _auto_device()
    model.use_checkpointing = False
    return model.eval().to(dev)


@torch.inference_mode()
def reconstruct_waveform(
    model: BandSplitConformerGenerator,
    audio: torch.Tensor,
    *,
    batch_size: int = 8,
) -> torch.Tensor:
    """Full-song continuous STFT + 50% Hann frame overlap-add with track-level normalization."""
    cfg = model.cfg
    if (
        audio.ndim != 2
        or audio.size(0) != 2
        or audio.size(1) == 0
        or not torch.isfinite(audio).all()
    ):
        raise ValueError("Expected finite, nonempty stereo audio of shape (2, T)")

    norm_audio, peak = track_peak_normalize(audio.float())
    if peak == 0.0:
        return audio.clone()

    device = next(model.parameters()).device
    spec = waveform_to_ms_spec(
        norm_audio.unsqueeze(0), n_fft=cfg.n_fft, hop_length=cfg.hop_length
    )[0]

    def _infer(batch_spec: torch.Tensor) -> torch.Tensor:
        out = model(batch_spec.to(device))
        return out.cpu()

    spec_out = overlap_add_spectrogram(
        spec,
        _infer,
        window_frames=cfg.num_frames,
        hop_frames=cfg.num_frames // 2,
        batch_size=batch_size,
    )
    recon = ms_spec_to_waveform(
        spec_out.unsqueeze(0),
        length=audio.size(1),
        n_fft=cfg.n_fft,
        hop_length=cfg.hop_length,
    )[0]
    if not torch.isfinite(recon).all():
        raise ValueError("Generator produced non-finite samples")
    return recon * peak


def reconstruct_waveform_onnx(
    onnx_path: Path,
    cfg: BandSplitConformerConfig,
    audio: torch.Tensor,
    *,
    batch_size: int = 8,
) -> torch.Tensor:
    """Run full-song track-level inference through the exported ONNX spectrogram graph."""
    import onnxruntime as ort

    if (
        audio.ndim != 2
        or audio.size(0) != 2
        or audio.size(1) == 0
        or not torch.isfinite(audio).all()
    ):
        raise ValueError("Expected finite, nonempty stereo audio of shape (2, T)")

    norm_audio, peak = track_peak_normalize(audio.float())
    if peak == 0.0:
        return audio.clone()

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    spec = waveform_to_ms_spec(
        norm_audio.unsqueeze(0), n_fft=cfg.n_fft, hop_length=cfg.hop_length
    )[0]

    def _infer(batch_spec: torch.Tensor) -> torch.Tensor:
        arr = batch_spec.numpy().astype(np.float32, copy=False)
        out = session.run(["spec_out"], {"spec": arr})[0]
        return torch.from_numpy(out)

    spec_out = overlap_add_spectrogram(
        spec,
        _infer,
        window_frames=cfg.num_frames,
        hop_frames=cfg.num_frames // 2,
        batch_size=batch_size,
    )
    recon = ms_spec_to_waveform(
        spec_out.unsqueeze(0),
        length=audio.size(1),
        n_fft=cfg.n_fft,
        hop_length=cfg.hop_length,
    )[0]
    return recon * peak


def create_blind_listening_kit(
    kit_root: Path,
    track_id: str,
    profile: str,
    original: torch.Tensor,
    mp3: torch.Tensor,
    recon: torch.Tensor,
    *,
    sample_rate: int = 44100,
    duration_s: int = 15,
    seed: int = 42,
) -> dict[str, str]:
    """Export level-matched 24-bit FLAC clips under blind opaque names (clip_a/b/c.flac).

    Returns the blind filename -> label mapping so the caller writes one answer_key.json
    outside the clip folders without ever leaking labels in clip filenames or formats.
    """
    clip_dir = kit_root / "clips" / track_id / profile
    clip_dir.mkdir(parents=True, exist_ok=False)

    min_len = min(original.size(-1), mp3.size(-1), recon.size(-1))
    length = min(min_len, duration_s * sample_rate)
    start = max(0, (min_len - length) // 2)
    stacked = torch.stack(
        [w[:, start : start + length].float() for w in (original, mp3, recon)]
    )
    rms = stacked.square().mean(dim=(1, 2), keepdim=True).sqrt()
    if rms.min() <= 1e-6:
        raise ValueError(f"Silent excerpt for blind kit: {track_id}/{profile}")

    stacked = stacked * (rms.min() / rms)
    max_amp = float(stacked.abs().max().item())
    if max_amp > 0.99:
        stacked = stacked * (0.99 / max_amp)

    labeled = list(zip(("original", "mp3", "v2"), stacked, strict=True))
    rng = random.Random(f"{seed}:{track_id}:{profile}")
    rng.shuffle(labeled)

    mapping: dict[str, str] = {}
    for slot, (label, clip) in zip(
        ("clip_a.flac", "clip_b.flac", "clip_c.flac"), labeled, strict=True
    ):
        sf.write(clip_dir / slot, clip.T.numpy(), sample_rate, subtype="PCM_24")
        mapping[slot] = label
    return mapping


def _file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _prepare_wikimedia_pairs(sources_root: Path, dest: Path) -> list[str]:
    sources = json.loads(MANIFEST.read_text())
    for item in sources:
        stem = item["id"]
        raw = sources_root / "sources" / item.get("filename", f"{stem}.flac")
        if _file_sha256(raw) != item["sha256"]:
            raise ValueError(f"Wikimedia source hash mismatch: {raw}")
        ref_flac = dest / f"{stem}.flac"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw),
                "-ar",
                "44100",
                "-ac",
                "2",
                "-sample_fmt",
                "s32",
                "-c:a",
                "flac",
                str(ref_flac),
            ],
            check=True,
        )
        for profile in VALIDATION_PROFILES:
            if profile.is_clean:
                continue
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(ref_flac),
                    "-map_metadata",
                    "-1",
                    "-c:a",
                    "libmp3lame",
                    *profile.ffmpeg_args,
                    str(dest / f"{stem}-{profile.name}.mp3"),
                ],
                check=True,
            )
    return [item["id"] for item in sources]


@click.group()
def cli() -> None:
    """v2 Band-Split Conformer inference, ONNX export, and graduation benchmark."""


@cli.command("reconstruct")
@click.option(
    "--checkpoint",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
)
@click.option(
    "--input",
    "source",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
)
@click.option("--output", type=click.Path(path_type=Path), required=True)
@click.option("--batch-size", default=8, type=int)
def reconstruct_cmd(
    checkpoint: Path, source: Path, output: Path, batch_size: int
) -> None:
    if output.suffix.lower() != ".flac" or output.exists():
        raise click.ClickException("Choose a new .flac output path")
    model = load_conformer_generator(checkpoint)
    audio = load_audio_segment(
        source, 0, -1, target_sr=model.cfg.sample_rate, channels=2
    )
    recon = reconstruct_waveform(model, audio, batch_size=batch_size)
    peak = float(recon.abs().max().item())
    if peak > 1.0:
        click.echo(
            "Peak exceeds 0 dBFS; attenuating cleanly to avoid FLAC clipping.", err=True
        )
        recon = recon / peak
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "output.flac"
        sf.write(staged, recon.T.numpy(), model.cfg.sample_rate, subtype="PCM_24")
        if source.suffix.lower() == ".mp3":
            copy_tags(source, staged)
        output.hardlink_to(staged)
    click.echo(f"Reconstructed -> {output}")


@cli.command("benchmark")
@click.option(
    "--checkpoint",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
)
@click.option("--data", type=click.Path(exists=True, path_type=Path), required=True)
@click.option("--corpus", type=click.Choice(["wikimedia", "moisesdb"]), required=True)
@click.option("--batch-size", default=8, type=int)
@click.option("--parent-run-id", default=None, type=str)
@click.option("--no-mlflow", is_flag=True)
def benchmark_cmd(
    checkpoint: Path,
    data: Path,
    corpus: str,
    batch_size: int,
    parent_run_id: str | None,
    no_mlflow: bool,
) -> None:
    import mlflow

    checkpoint = checkpoint.resolve()
    model = load_conformer_generator(checkpoint)
    profiles = VALIDATION_PROFILES

    def _run(run_id: str | None) -> None:
        kit_root = (
            data / "listening_v2_blind" / (run_id or f"{checkpoint.name}-{corpus}")
        )
        answer_key: dict[str, dict[str, dict[str, str]]] = {}
        results: dict[str, dict[str, dict[str, float]]] = {p.name: {} for p in profiles}

        with TemporaryDirectory(dir=data) as tmp:
            tmp_path = Path(tmp)
            if corpus == "wikimedia":
                sources_root = data / "listening_v2"
                stems = _prepare_wikimedia_pairs(sources_root, tmp_path)
            else:
                meta = data / "moisesdb_metadata.json"
                _, stems = split_stems_by_artist(
                    sorted(p.stem for p in (data / "lossless").glob("*.flac")),
                    meta_path=meta,
                    val_split=0.2,
                    seed=42,
                )

            for stem in stems:
                ref_path = (
                    tmp_path / f"{stem}.flac"
                    if corpus == "wikimedia"
                    else data / "lossless" / f"{stem}.flac"
                )
                ref = load_audio_segment(
                    ref_path, 0, -1, target_sr=model.cfg.sample_rate
                )
                for profile in profiles:
                    if profile.is_clean:
                        lossy = ref.clone()
                    elif corpus == "wikimedia":
                        lossy = load_audio_segment(
                            tmp_path / f"{stem}-{profile.name}.mp3",
                            0,
                            -1,
                            target_sr=model.cfg.sample_rate,
                        )
                    else:
                        # Encode deterministic profile on the fly if not already present
                        cand = data / "lossy" / profile.name / f"{stem}.mp3"
                        if not cand.is_file():
                            cand = tmp_path / f"{stem}-{profile.name}.mp3"
                            subprocess.run(
                                [
                                    "ffmpeg",
                                    "-nostdin",
                                    "-v",
                                    "error",
                                    "-y",
                                    "-i",
                                    str(ref_path),
                                    "-map_metadata",
                                    "-1",
                                    "-c:a",
                                    "libmp3lame",
                                    *profile.ffmpeg_args,
                                    str(cand),
                                ],
                                check=True,
                            )
                        lossy = load_audio_segment(
                            cand, 0, -1, target_sr=model.cfg.sample_rate
                        )

                    recon = reconstruct_waveform(model, lossy, batch_size=batch_size)
                    row = evaluate_track_metrics(
                        ref,
                        lossy,
                        recon,
                        profile=profile.name,
                        sample_rate=model.cfg.sample_rate,
                        n_fft=model.cfg.n_fft,
                    )
                    results[profile.name][stem] = row
                    if not no_mlflow:
                        mlflow.log_dict(row, f"tracks/{stem}-{profile.name}.json")
                    print(
                        f"  {stem:28s} [{profile.name:5s}] "
                        f"inSDR={row['inband_si_sdr_delta']:+.3f}dB "
                        f"lsd80={row['lsd80_mp3']:.2f}->{row['lsd80_recon']:.2f} "
                        f"hf16={row['hf16_recon']:+.2f} hf19.5={row['hf19_5_recon']:+.2f}",
                        flush=True,
                    )
                    if (
                        corpus == "wikimedia" or stem in MOISES_LISTEN_STEMS
                    ) and not profile.is_clean:
                        mapping = create_blind_listening_kit(
                            kit_root, stem, profile.name, ref, lossy, recon
                        )
                        answer_key.setdefault(stem, {})[profile.name] = mapping

        if answer_key:
            kit_root.mkdir(parents=True, exist_ok=True)
            (kit_root / "answer_key.json").write_text(json.dumps(answer_key, indent=2))

        summaries: dict[str, dict[str, float]] = {}
        for pname, track_map in results.items():
            summary = summarize_profile(list(track_map.values()), pname)
            summaries[pname] = summary
            if not no_mlflow:
                mlflow.log_metrics({f"{k}_{pname}": v for k, v in summary.items()})
            print(f"SUMMARY [{pname}]: {json.dumps(summary, indent=2)}", flush=True)

        if not no_mlflow:
            mlflow.log_dict(results, "results.json")
            mlflow.log_dict(summaries, "summaries.json")

    if no_mlflow:
        _run(None)
        return

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI))
    exp = mlflow.get_experiment_by_name(EXPERIMENT_NAME)
    exp_id = (
        exp.experiment_id
        if exp is not None
        else mlflow.create_experiment(EXPERIMENT_NAME)
    )
    tags = {"corpus": corpus, "scope": "full-song", "model_version": model.cfg.version}
    if parent_run_id:
        tags["mlflow.parentRunId"] = parent_run_id

    with mlflow.start_run(
        experiment_id=exp_id,
        run_name=f"{checkpoint.name}-{corpus}",
        tags=tags,
    ) as run:
        try:
            mlflow.log_params(
                {
                    "checkpoint": str(checkpoint),
                    "version": model.cfg.version,
                    "n_fft": model.cfg.n_fft,
                    "hop_length": model.cfg.hop_length,
                    "num_frames": model.cfg.num_frames,
                    "gain": "track-level peak",
                }
            )
            mlflow.log_artifact(str(checkpoint / "config.json"))
            _run(run.info.run_id)
        except Exception:
            mlflow.log_text(traceback.format_exc(), "error.txt")
            raise


if __name__ == "__main__":
    cli()
