"""Run full-song v2 evaluations on Colab GPU and log matched CBR + v2 qualification runs to local MLflow."""

from __future__ import annotations

import json
import os
import subprocess
import tarfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import click
import soundfile as sf
import torch
from mutagen.mp3 import MP3, BitrateMode

from model.v2.benchmark import (
    LISTEN,
    MANIFEST,
    digest,
    listening_kit,
    scores,
    summarize,
    validation_stems,
)
from model.v2.colab_run import (
    colab_exec,
    sync_code_bundle,
    upload_directory_parallel,
)
from model.v2.dataset import load_audio_segment
from model.v2.diagnostics import clean_scores
from model.v2.eval_metrics import evaluate_track_metrics, summarize_profile
from model.v2.infer import (
    create_blind_listening_kit,
    load_conformer_generator,
    reconstruct_waveform,
)
from model.v2.mlflow_sync import DEFAULT_TRACKING_URI, EXPERIMENT_NAME
from model.v2.regression import PROTOCOL, log_comparisons

os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

V2QUAL_PROTOCOL = "v2-clamped80-vbr-v1"
CBR_RATES = ("128", "256", "320")
V2QUAL_PROFILES = ("128", "v2", "256", "320", "clean")
CLIP_SAMPLES = 15 * 44100


def verify_wikimedia_sources(sources_root: Path) -> list[str]:
    """Verify raw Wikimedia source files match wikimedia.json SHA-256 digests."""
    sources = json.loads(MANIFEST.read_text())
    for source in sources:
        stem = source["id"]
        raw = sources_root / "sources" / source.get("filename", f"{stem}.flac")
        if not raw.is_file():
            raise FileNotFoundError(f"Missing Wikimedia source recording: {raw}")
        if digest(raw) != source["sha256"]:
            raise ValueError(f"Wikimedia source hash mismatch: {raw}")
    return [source["id"] for source in sources]


def _extract_center_clip(
    wave: torch.Tensor, length: int = CLIP_SAMPLES
) -> torch.Tensor:
    start = (wave.size(-1) - length) // 2
    if start < 0:
        raise ValueError(
            f"Waveform shorter than listening excerpt ({wave.size(-1)} < {length})"
        )
    return wave[:, start : start + length].float().cpu()


def evaluate_remote_corpus(
    checkpoint: Path,
    corpus: str,
    *,
    inputs_dir: Path,
    lossless_dir: Path | None,
    vbr_dir: Path | None,
    out_dir: Path,
    stems: list[str],
    batch_size: int = 8,
    device: str | None = None,
) -> Path:
    """Run full-song GPU inference once per (track, profile) and export metrics + 15s listening clips."""
    out_dir.mkdir(parents=True, exist_ok=True)
    clips_dir = out_dir / "recon_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    model = load_conformer_generator(checkpoint, prefer_ema=True, device=device)
    if model.cfg.sample_rate != 44100 or model.cfg.in_channels != 2:
        raise ValueError("Regression scoring requires 44.1 kHz stereo")
    weights = (
        checkpoint / "ema_generator.safetensors"
        if (checkpoint / "ema_generator.safetensors").is_file()
        else checkpoint / "generator.safetensors"
    )
    ood = corpus == "wikimedia"
    listen_stems = set(stems) if ood else set(LISTEN)

    cbr_results: dict[str, dict[str, dict[str, float]]] = {r: {} for r in CBR_RATES}
    cbr_clean: dict[str, dict[str, float]] = {}
    cbr_hashes: dict[str, str] = {}
    v2_results: dict[str, dict[str, dict[str, float]]] = {
        p: {} for p in V2QUAL_PROFILES
    }
    v2_hashes: dict[str, str] = {}

    model_device = next(model.parameters()).device
    metric_device = model_device if model_device.type == "cuda" else torch.device("cpu")

    def _v2_metrics(
        ref_t: torch.Tensor, mp3_t: torch.Tensor, rec_t: torch.Tensor, profile: str
    ) -> dict[str, float]:
        if metric_device.type == "cuda":
            try:
                res = evaluate_track_metrics(
                    ref_t.to(metric_device),
                    mp3_t.to(metric_device),
                    rec_t.to(metric_device),
                    profile=profile,
                    sample_rate=44100,
                    n_fft=2048,
                )
            except RuntimeError as err:
                if "CUFFT" not in str(err) and "out of memory" not in str(err).lower():
                    raise
                torch.backends.cuda.cufft_plan_cache.clear()
                torch.cuda.empty_cache()
                return evaluate_track_metrics(
                    ref_t, mp3_t, rec_t, profile=profile, sample_rate=44100, n_fft=2048
                )
            finally:
                torch.backends.cuda.cufft_plan_cache.clear()
                torch.cuda.empty_cache()
            return res
        return evaluate_track_metrics(
            ref_t, mp3_t, rec_t, profile=profile, sample_rate=44100, n_fft=2048
        )

    progress_dir = out_dir / "progress"
    progress_dir.mkdir(parents=True, exist_ok=True)
    gen_sha = digest(weights)

    t_start = time.monotonic()
    with ThreadPoolExecutor(max_workers=1) as cpu_pool:
        for idx, stem in enumerate(stems, 1):
            prog_file = progress_dir / f"{stem}.json"
            if prog_file.is_file():
                cached = json.loads(prog_file.read_text())
                if cached.get("generator_sha256") == gen_sha:
                    cbr_hashes.update(cached["cbr_hashes"])
                    v2_hashes.update(cached["v2_hashes"])
                    cbr_clean[stem] = cached["cbr_clean"]
                    for rate, row in cached["cbr_results"].items():
                        cbr_results[rate][stem] = row
                    for pname, row in cached["v2_results"].items():
                        v2_results.setdefault(pname, {})[stem] = row
                    print(f"[{idx:2d}/{len(stems)}] {stem:32s} (cached)", flush=True)
                    continue

            stem_cbr_hashes: dict[str, str] = {}
            stem_v2_hashes: dict[str, str] = {}
            stem_cbr_rows: dict[str, dict[str, float]] = {}
            stem_v2_rows: dict[str, dict[str, float]] = {}

            ref_path = (
                inputs_dir / f"{stem}.wav"
                if ood
                else (lossless_dir or inputs_dir) / f"{stem}.flac"
            )
            ref_hash = digest(ref_path)
            stem_cbr_hashes[ref_path.name] = ref_hash
            stem_v2_hashes[ref_path.name] = ref_hash
            ref = load_audio_segment(ref_path, 0, -1)

            # Clean pass-through
            recon_clean = reconstruct_waveform(model, ref, batch_size=batch_size)
            clean_fut = cpu_pool.submit(clean_scores, ref, recon_clean)
            stem_v2_rows["clean"] = _v2_metrics(ref, ref, recon_clean, "clean")
            del recon_clean

            # Historical CBR profiles (128, 256, 320) -> scored under BOTH protocols from exact same recon
            cbr_futs: dict[str, object] = {}
            for rate in CBR_RATES:
                mp3_path = (
                    inputs_dir / f"{stem}-{rate}.mp3"
                    if ood
                    else inputs_dir / rate / f"{stem}.mp3"
                )
                info = MP3(mp3_path).info
                audio = load_audio_segment(mp3_path, 0, -1)
                if (
                    audio.shape != ref.shape
                    or info.bitrate_mode != BitrateMode.CBR
                    or round(info.bitrate / 1000) != int(rate)
                ):
                    raise ValueError(f"Misaligned or mislabeled CBR input {mp3_path}")
                mp3_hash = digest(mp3_path)
                stem_cbr_hashes[f"{stem}-{rate}.mp3"] = mp3_hash
                stem_v2_hashes[f"{stem}-{rate}.mp3"] = mp3_hash

                recon = reconstruct_waveform(model, audio, batch_size=batch_size)
                cbr_futs[rate] = cpu_pool.submit(scores, ref, audio, recon)
                stem_v2_rows[rate] = _v2_metrics(ref, audio, recon, rate)
                if stem in listen_stems:
                    clip = _extract_center_clip(recon)
                    sf.write(
                        clips_dir / f"{stem}__{rate}.wav",
                        clip.T.numpy(),
                        44100,
                        subtype="FLOAT",
                    )
                del audio, recon

            # Separate VBR -V2 profile -> scored ONLY under v2 qualification protocol
            vbr_path = (vbr_dir or inputs_dir) / f"{stem}-v2.mp3"
            if vbr_path.is_file():
                audio_v2 = load_audio_segment(vbr_path, 0, -1)
                if audio_v2.shape != ref.shape:
                    raise ValueError(f"Misaligned VBR input {vbr_path}")
                stem_v2_hashes[f"{stem}-v2.mp3"] = digest(vbr_path)
                recon_v2 = reconstruct_waveform(model, audio_v2, batch_size=batch_size)
                stem_v2_rows["v2"] = _v2_metrics(ref, audio_v2, recon_v2, "v2")
                if stem in listen_stems:
                    clip = _extract_center_clip(recon_v2)
                    sf.write(
                        clips_dir / f"{stem}__v2.wav",
                        clip.T.numpy(),
                        44100,
                        subtype="FLOAT",
                    )
                del audio_v2, recon_v2
            else:
                v2_results.pop("v2", None)

            # Drain overlapped CPU scoring futures for this stem before moving on
            stem_clean = clean_fut.result()
            for rate, fut in cbr_futs.items():
                stem_cbr_rows[rate] = fut.result()  # type: ignore[union-attr]

            cbr_hashes.update(stem_cbr_hashes)
            v2_hashes.update(stem_v2_hashes)
            cbr_clean[stem] = stem_clean
            for rate, row in stem_cbr_rows.items():
                cbr_results[rate][stem] = row
            for pname, row in stem_v2_rows.items():
                v2_results.setdefault(pname, {})[stem] = row

            prog_tmp = progress_dir / f"{stem}.json.tmp"
            prog_tmp.write_text(
                json.dumps(
                    {
                        "generator_sha256": gen_sha,
                        "cbr_hashes": stem_cbr_hashes,
                        "v2_hashes": stem_v2_hashes,
                        "cbr_clean": stem_clean,
                        "cbr_results": stem_cbr_rows,
                        "v2_results": stem_v2_rows,
                    }
                )
            )
            prog_tmp.replace(prog_file)

            dt = time.monotonic() - t_start
            r128 = cbr_results["128"][stem]
            r320 = cbr_results["320"][stem]
            print(
                f"[{idx:2d}/{len(stems)}] {stem:32s} ({dt:5.0f}s) "
                f"clean={cbr_clean[stem]['snr_db']:.1f}dB | "
                f"128: SDR={r128['si_sdr_delta']:+.3f} hf16={r128['hf16_recon']:+.2f} | "
                f"320: SDR={r320['si_sdr_delta']:+.3f} hf19.5={r320['hf19_5_recon']:+.2f}",
                flush=True,
            )

    bundle = {
        "corpus": corpus,
        "stems": stems,
        "checkpoint_name": checkpoint.name,
        "generator_sha256": digest(weights),
        "weights_filename": weights.name,
        "model_version": model.cfg.version,
        "hop": model.cfg.num_frames // 2 * model.cfg.hop_length,
        "num_frames": model.cfg.num_frames,
        "hop_length": model.cfg.hop_length,
        "n_fft": model.cfg.n_fft,
        "sample_rate": model.cfg.sample_rate,
        "device": str(next(model.parameters()).device),
        "torch": torch.__version__,
        "cbr_hashes": cbr_hashes,
        "cbr_clean": cbr_clean,
        "cbr_results": cbr_results,
        "v2_hashes": v2_hashes,
        "v2_results": v2_results,
    }
    bundle_path = out_dir / "eval_bundle.json"
    bundle_path.write_text(json.dumps(bundle, indent=2))
    return bundle_path


def _local_input_paths(
    data: Path, corpus: str, stems: list[str], vbr_dir: Path | None
) -> tuple[dict[str, Path], dict[str, Path]]:
    """Return exact local file maps for historical CBR and v2 qualification SHA-256 checks."""
    ood = corpus == "wikimedia"
    wiki_in = data / "listening_v2" / "inputs"
    cbr_paths: dict[str, Path] = {}
    v2_paths: dict[str, Path] = {}
    for stem in stems:
        ref = wiki_in / f"{stem}.wav" if ood else data / "lossless" / f"{stem}.flac"
        cbr_paths[ref.name] = ref
        v2_paths[ref.name] = ref
        for rate in CBR_RATES:
            mp3 = (
                wiki_in / f"{stem}-{rate}.mp3"
                if ood
                else data / "lossy" / rate / f"{stem}.mp3"
            )
            cbr_paths[f"{stem}-{rate}.mp3"] = mp3
            v2_paths[f"{stem}-{rate}.mp3"] = mp3
        if vbr_dir is not None:
            v2_mp3 = vbr_dir / f"{stem}-v2.mp3"
            if v2_mp3.is_file():
                v2_paths[f"{stem}-v2.mp3"] = v2_mp3
    return cbr_paths, v2_paths


def log_remote_bundle(
    bundle_path: Path,
    clips_dir: Path,
    *,
    local_checkpoint: Path,
    data: Path,
    parent_run_id: str,
    against: tuple[str, ...] = (),
    vbr_dir: Path | None = None,
    colab_session: str = "",
    tracking_uri: str | None = None,
) -> tuple[str, str]:
    """Verify SHA-256 integrity, write blind 24-bit FLAC listening kits, and log CBR + v2qual runs."""
    import mlflow

    bundle = json.loads(bundle_path.read_text())
    corpus = str(bundle["corpus"])
    stems = list(bundle["stems"])
    ood = corpus == "wikimedia"

    # 1. Verify checkpoint weights match local checkpoint byte-for-byte
    local_weights = local_checkpoint / str(bundle["weights_filename"])
    if not local_weights.is_file():
        raise FileNotFoundError(f"Missing local checkpoint weights: {local_weights}")
    if digest(local_weights) != bundle["generator_sha256"]:
        raise ValueError(
            f"Remote generator SHA-256 mismatch for {local_weights}: "
            f"{digest(local_weights)} != {bundle['generator_sha256']}"
        )

    # 2. Verify Wikimedia raw sources + EVERY local input file matches what Colab scored
    if ood:
        verify_wikimedia_sources(data / "listening_v2")
    cbr_paths, v2_paths = _local_input_paths(data, corpus, stems, vbr_dir)
    local_cbr_hashes = {k: digest(p) for k, p in cbr_paths.items()}
    if local_cbr_hashes != bundle["cbr_hashes"]:
        raise ValueError(
            "Remote CBR input SHA-256 digests do not match local baseline files"
        )
    local_v2_hashes = {k: digest(p) for k, p in v2_paths.items()}
    if local_v2_hashes != bundle["v2_hashes"]:
        raise ValueError(
            "Remote v2-qual input SHA-256 digests do not match local files"
        )

    mlflow.set_tracking_uri(
        tracking_uri or os.getenv("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI)
    )
    experiment = mlflow.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        raise ValueError(f"MLflow experiment {EXPERIMENT_NAME!r} not found")
    if mlflow.get_run(parent_run_id).info.experiment_id != experiment.experiment_id:
        raise ValueError("Parent run must belong to the GAN experiment")

    listen_stems = stems if ood else [s for s in LISTEN if s in stems]
    ckpt_label = local_checkpoint.name

    # --- RUN 1: Matched historical CBR comparison (exact benchmark.py + regression.py protocol) ---
    cbr_tags = {
        "mlflow.parentRunId": parent_run_id,
        "corpus": corpus,
        "scope": "full-song",
    }
    if colab_session:
        cbr_tags["colab_session"] = colab_session

    with mlflow.start_run(
        experiment_id=experiment.experiment_id,
        run_name=f"{ckpt_label}-{corpus}",
        tags=cbr_tags,
    ) as cbr_run:
        try:
            cbr_run_id = cbr_run.info.run_id
            params = {
                "checkpoint": ckpt_label,
                "generator_sha256": bundle["generator_sha256"],
                "metric_protocol": PROTOCOL,
                "model_version": bundle["model_version"],
                "hop": bundle["hop"],
                "window": "Hann",
                "device": bundle["device"],
                "torch": bundle["torch"],
                "n_fft": 2048,
                "stft_hop": 512,
                "gain": "track-level peak",
                "sample_rate": 44100,
            }
            if ood:
                params["ffmpeg"] = subprocess.check_output(
                    ["ffmpeg", "-version"], text=True
                ).splitlines()[0]
                mlflow.log_artifact(str(MANIFEST))
            mlflow.log_params(params)
            mlflow.log_artifact(str(local_checkpoint / "config.json"))

            cbr_results = bundle["cbr_results"]
            cbr_clean = bundle["cbr_clean"]
            for rate, track_map in cbr_results.items():
                for stem, row in track_map.items():
                    mlflow.log_dict(row, f"tracks/{stem}-{rate}.json")

            mlflow.log_dict(cbr_clean, "clean.json")
            mlflow.log_metrics(
                {
                    "clean_min_snr_db": min(x["snr_db"] for x in cbr_clean.values()),
                    "clean_below_target": sum(
                        x["snr_db"] <= 50 for x in cbr_clean.values()
                    ),
                }
            )
            mlflow.log_dict(local_cbr_hashes, "input_sha256.json")
            for rate, track_map in cbr_results.items():
                summary = summarize(list(track_map.values()), int(rate))
                mlflow.log_metrics({f"{k}_{rate}": v for k, v in summary.items()})
            mlflow.log_dict(cbr_results, "results.json")
            log_comparisons(corpus, cbr_results, local_cbr_hashes, against)

            # Write blind 24-bit FLAC listening kit (A.flac / B.flac / C.flac + private answer_key.json)
            kit_out = data / "listening_v2" / cbr_run_id
            answers: dict[str, dict[str, str]] = {}
            for stem in listen_stems:
                ref_key = f"{stem}.wav" if ood else f"{stem}.flac"
                ref = _extract_center_clip(
                    load_audio_segment(cbr_paths[ref_key], 0, -1)
                )
                for rate in CBR_RATES:
                    clip_file = clips_dir / f"{stem}__{rate}.wav"
                    if not clip_file.is_file():
                        continue
                    mp3 = _extract_center_clip(
                        load_audio_segment(cbr_paths[f"{stem}-{rate}.mp3"], 0, -1)
                    )
                    recon_clip = load_audio_segment(clip_file, 0, -1)
                    answers[f"{stem}/{rate}"] = listening_kit(
                        kit_out / "clips" / stem / rate, (ref, mp3, recon_clip)
                    )
            if answers:
                kit_out.mkdir(parents=True, exist_ok=True)
                pending = kit_out / "answer_key.tmp"
                with pending.open("x") as fh:
                    json.dump(answers, fh, sort_keys=True, indent=2)
                pending.replace(kit_out / "answer_key.json")
        except Exception:
            mlflow.log_text(traceback.format_exc(), "error.txt")
            raise

    # --- RUN 2: Strictly separate v2 VBR / clamped -80 dB LSD qualification ---
    v2_tags = {
        "mlflow.parentRunId": parent_run_id,
        "corpus": corpus,
        "scope": "full-song-v2qual",
        "model_version": bundle["model_version"],
    }
    if colab_session:
        v2_tags["colab_session"] = colab_session

    with mlflow.start_run(
        experiment_id=experiment.experiment_id,
        run_name=f"{ckpt_label}-{corpus}-v2qual",
        tags=v2_tags,
    ) as v2_run:
        try:
            v2_run_id = v2_run.info.run_id
            v2_results = bundle["v2_results"]
            mlflow.log_params(
                {
                    "checkpoint": ckpt_label,
                    "generator_sha256": bundle["generator_sha256"],
                    "metric_protocol": V2QUAL_PROTOCOL,
                    "model_version": bundle["model_version"],
                    "profiles": ",".join(v2_results.keys()),
                    "n_fft": bundle["n_fft"],
                    "hop_length": bundle["hop_length"],
                    "num_frames": bundle["num_frames"],
                    "gain": "track-level peak",
                    "device": bundle["device"],
                    "sample_rate": 44100,
                }
            )
            mlflow.log_artifact(str(local_checkpoint / "config.json"))
            mlflow.log_dict(local_v2_hashes, "input_sha256_v2qual.json")
            summaries: dict[str, dict[str, float]] = {}
            for pname, track_map in v2_results.items():
                if not track_map:
                    continue
                for stem, row in track_map.items():
                    mlflow.log_dict(row, f"tracks/{stem}-{pname}.json")
                summary = summarize_profile(list(track_map.values()), pname)
                summaries[pname] = summary
                mlflow.log_metrics({f"{k}_{pname}": v for k, v in summary.items()})
            mlflow.log_dict(v2_results, "results.json")
            mlflow.log_dict(summaries, "summaries.json")

            # Blind listening kit including VBR -V2 (clip_a/b/c.flac + private answer_key.json)
            v2_kit_root = data / "listening_v2_blind" / v2_run_id
            v2_answers: dict[str, dict[str, dict[str, str]]] = {}
            for stem in listen_stems:
                ref_key = f"{stem}.wav" if ood else f"{stem}.flac"
                ref = _extract_center_clip(load_audio_segment(v2_paths[ref_key], 0, -1))
                for pname in ("128", "v2", "256", "320"):
                    clip_file = clips_dir / f"{stem}__{pname}.wav"
                    mp3_key = f"{stem}-{pname}.mp3"
                    if not clip_file.is_file() or mp3_key not in v2_paths:
                        continue
                    mp3 = _extract_center_clip(
                        load_audio_segment(v2_paths[mp3_key], 0, -1)
                    )
                    recon_clip = load_audio_segment(clip_file, 0, -1)
                    mapping = create_blind_listening_kit(
                        v2_kit_root, stem, pname, ref, mp3, recon_clip
                    )
                    v2_answers.setdefault(stem, {})[pname] = mapping
            if v2_answers:
                v2_kit_root.mkdir(parents=True, exist_ok=True)
                (v2_kit_root / "answer_key.json").write_text(
                    json.dumps(v2_answers, indent=2, sort_keys=True)
                )
        except Exception:
            mlflow.log_text(traceback.format_exc(), "error.txt")
            raise

    return cbr_run_id, v2_run_id


def _download_tar_chunks(session: str, remote_tar: str, local_tar: Path) -> None:
    """Split a remote archive into 14 MB chunks on Colab and download reliably."""
    raw = colab_exec(
        session,
        f"""
import hashlib, json, os
src = {remote_tar!r}
chunk_sz = 14 * 1024 * 1024
parts = []
digest = hashlib.sha256()
with open(src, "rb") as fh:
    idx = 0
    while block := fh.read(chunk_sz):
        digest.update(block)
        p = f"{{src}}.part{{idx}}"
        with open(p, "wb") as out:
            out.write(block)
        parts.append(p)
        idx += 1
print(json.dumps({{"parts": parts, "sha256": digest.hexdigest()}}))
""",
    )
    info = json.loads(raw.strip().splitlines()[-1])
    parts = list(info["parts"])
    expected_sha = str(info["sha256"])

    import hashlib

    actual = hashlib.sha256()
    with TemporaryDirectory(dir=local_tar.parent) as td, local_tar.open("wb") as out:
        part_tmp = Path(td) / "part.bin"
        for remote_part in parts:
            for attempt in range(4):
                proc = subprocess.run(
                    ["colab", "download", "-s", session, remote_part, str(part_tmp)],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if proc.returncode == 0:
                    break
                if attempt == 3:
                    raise RuntimeError(
                        f"colab download failed for {remote_part}: {proc.stderr}"
                    )
                time.sleep(2.0 * (attempt + 1))
            data_bytes = part_tmp.read_bytes()
            actual.update(data_bytes)
            out.write(data_bytes)
            subprocess.run(
                ["colab", "rm", "-s", session, remote_part],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    if actual.hexdigest() != expected_sha:
        raise ValueError(f"Downloaded archive SHA-256 mismatch for {remote_tar}")


@click.group()
def cli() -> None:
    """Colab GPU full-song evaluation runner and local MLflow logger."""


@cli.command("remote")
@click.option(
    "--checkpoint", type=click.Path(exists=True, path_type=Path), required=True
)
@click.option("--corpus", type=click.Choice(["wikimedia", "moisesdb"]), required=True)
@click.option(
    "--inputs-dir", type=click.Path(exists=True, path_type=Path), required=True
)
@click.option(
    "--lossless-dir", type=click.Path(exists=True, path_type=Path), default=None
)
@click.option("--vbr-dir", type=click.Path(exists=True, path_type=Path), default=None)
@click.option("--out-dir", type=click.Path(path_type=Path), required=True)
@click.option("--stems-json", type=str, required=True)
@click.option("--batch-size", default=8, type=int)
def remote_cmd(
    checkpoint: Path,
    corpus: str,
    inputs_dir: Path,
    lossless_dir: Path | None,
    vbr_dir: Path | None,
    out_dir: Path,
    stems_json: str,
    batch_size: int,
) -> None:
    stems = json.loads(stems_json)
    bundle = evaluate_remote_corpus(
        checkpoint,
        corpus,
        inputs_dir=inputs_dir,
        lossless_dir=lossless_dir,
        vbr_dir=vbr_dir,
        out_dir=out_dir,
        stems=stems,
        batch_size=batch_size,
    )
    print(f"REMOTE_EVAL_DONE {bundle}", flush=True)


@cli.command("run")
@click.option("--session", default="v2-conformer", type=str)
@click.option("--remote-checkpoint", required=True, type=str)
@click.option(
    "--local-checkpoint",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
)
@click.option("--corpus", type=click.Choice(["wikimedia", "moisesdb"]), required=True)
@click.option(
    "--data",
    type=click.Path(exists=True, path_type=Path),
    default=Path("/Users/rohanprasenkedari/Projects/audioreconstruction/data"),
)
@click.option("--parent-run-id", required=True, type=str)
@click.option("--against", multiple=True)
@click.option("--batch-size", default=8, type=int)
@click.option("--workers", default=8, type=int)
def run_cmd(
    session: str,
    remote_checkpoint: str,
    local_checkpoint: Path,
    corpus: str,
    data: Path,
    parent_run_id: str,
    against: tuple[str, ...],
    batch_size: int,
    workers: int,
) -> None:
    """Stage exact inputs, run GPU eval on Colab, verify hashes, and log to local MLflow."""
    repo_root = Path(__file__).resolve().parents[3]
    sync_code_bundle(session, repo_root)

    vbr_root = data / "listening_v2" / "vbr_v2_inputs" / corpus
    if corpus == "wikimedia":
        stems = verify_wikimedia_sources(data / "listening_v2")
        upload_directory_parallel(
            session,
            data / "listening_v2" / "inputs",
            "/content/eval_inputs/wikimedia",
            patterns=("*.wav", "*.mp3"),
            workers=workers,
        )
        if vbr_root.is_dir():
            upload_directory_parallel(
                session,
                vbr_root,
                "/content/eval_inputs/wikimedia_v2",
                patterns=("*.mp3",),
                workers=workers,
            )
        remote_inputs = "/content/eval_inputs/wikimedia"
        remote_lossless = None
        remote_vbr = "/content/eval_inputs/wikimedia_v2" if vbr_root.is_dir() else None
    else:
        stems = validation_stems(data)
        # Upload ONLY the 48 val tracks' CBR MP3s + VBR -V2 MP3s (lossless FLACs are already in /content/data/lossless)
        stem_set = set(stems)
        for rate in CBR_RATES:
            with TemporaryDirectory() as stage:
                stage_dir = Path(stage)
                for s in stems:
                    src = data / "lossy" / rate / f"{s}.mp3"
                    (stage_dir / src.name).symlink_to(src)
                upload_directory_parallel(
                    session,
                    stage_dir,
                    f"/content/eval_inputs/moisesdb/{rate}",
                    patterns=("*.mp3",),
                    workers=workers,
                )
        if vbr_root.is_dir():
            with TemporaryDirectory() as stage:
                stage_dir = Path(stage)
                for s in stem_set:
                    src = vbr_root / f"{s}-v2.mp3"
                    if src.is_file():
                        (stage_dir / src.name).symlink_to(src)
                upload_directory_parallel(
                    session,
                    stage_dir,
                    "/content/eval_inputs/moisesdb_v2",
                    patterns=("*.mp3",),
                    workers=workers,
                )
        remote_inputs = "/content/eval_inputs/moisesdb"
        remote_lossless = "/content/data/lossless"
        remote_vbr = "/content/eval_inputs/moisesdb_v2" if vbr_root.is_dir() else None

    remote_out = f"/content/eval_out/{corpus}_{local_checkpoint.name}"
    cmd = [
        "python3",
        "-u",
        "-m",
        "model.v2.colab_eval",
        "remote",
        "--checkpoint",
        remote_checkpoint,
        "--corpus",
        corpus,
        "--inputs-dir",
        remote_inputs,
        "--out-dir",
        remote_out,
        "--stems-json",
        json.dumps(stems),
        "--batch-size",
        str(batch_size),
    ]
    if remote_lossless:
        cmd.extend(["--lossless-dir", remote_lossless])
    if remote_vbr:
        cmd.extend(["--vbr-dir", remote_vbr])

    code = f"""
import os, subprocess, tarfile
os.chdir("/content/repo")
os.makedirs({remote_out!r}, exist_ok=True)
env = dict(os.environ, MLFLOW_DISABLE_AGENT_HINT="1")
env["PYTHONPATH"] = "/content/repo/packages" + os.pathsep + env.get("PYTHONPATH", "")
with subprocess.Popen({cmd!r}, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
    for line in proc.stdout:
        print(line, end="", flush=True)
    if proc.wait():
        raise SystemExit(proc.returncode)
tar_path = {remote_out!r} + ".tar.gz"
with tarfile.open(tar_path, "w:gz") as tf:
    tf.add(os.path.join({remote_out!r}, "eval_bundle.json"), arcname="eval_out/eval_bundle.json")
    clips_path = os.path.join({remote_out!r}, "recon_clips")
    if os.path.isdir(clips_path):
        tf.add(clips_path, arcname="eval_out/recon_clips")
print(f"ARCHIVE_READY {{tar_path}} ({{os.path.getsize(tar_path)/1e6:.1f}} MB)", flush=True)
"""
    with subprocess.Popen(
        ["colab", "exec", "-s", session, "--timeout", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(code)
        proc.stdin.close()
        for line in proc.stdout:
            print(line, end="", flush=True)
        if proc.wait():
            raise click.ClickException(f"Remote evaluation failed ({proc.returncode})")

    with TemporaryDirectory() as td:
        local_tar = Path(td) / "eval_out.tar.gz"
        _download_tar_chunks(session, f"{remote_out}.tar.gz", local_tar)
        with tarfile.open(local_tar, "r:gz") as tf:
            tf.extractall(td, filter="data")
        extracted = Path(td) / "eval_out"
        cbr_run_id, v2_run_id = log_remote_bundle(
            extracted / "eval_bundle.json",
            extracted / "recon_clips",
            local_checkpoint=local_checkpoint.resolve(),
            data=data,
            parent_run_id=parent_run_id,
            against=against,
            vbr_dir=vbr_root if vbr_root.is_dir() else None,
            colab_session=session,
        )
        click.echo(f"Logged CBR comparison run: {cbr_run_id}")
        click.echo(f"Logged v2-qual run:        {v2_run_id}")

    # Clean up remote archive to preserve Colab disk space
    colab_exec(
        session,
        f"import os, shutil; shutil.rmtree({remote_out!r}, ignore_errors=True); "
        f"os.path.exists({remote_out + '.tar.gz'!r}) and os.remove({remote_out + '.tar.gz'!r})",
    )


if __name__ == "__main__":
    cli()
