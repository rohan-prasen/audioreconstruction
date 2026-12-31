"""Reproduce the README benchmark end to end.

    uv run python -m benchmarks.run_benchmark --workdir /tmp/audio-bench

With --v2-onnx, the baseline and the model share one float decode.
This mode needs torch and onnxruntime instead of the CLI. It always
recomputes predictions and defaults to results/v2/.

Default CLI workflow, for each rights-cleared source below:
  1. downloads the lossless source from Wikimedia Commons and verifies
     its SHA-256 even when cached in --workdir,
  2. cuts a fixed 30 s excerpt starting at 1:00, resampled to
     44.1 kHz stereo (the mono Palestrina recording is duplicated to
     both channels by ffmpeg's -ac 2),
  3. encodes MP3 with ffmpeg/libmp3lame CBR at 128/256/320 kbps and
     decodes it back to WAV with ffmpeg,
  4. reconstructs the MP3 itself with the published
     `audioreconstructor` CLI (must be on PATH; run
     `audioreconstructor setup` once first) -- the exact path a user
     runs, not a pre-decoded WAV,
  5. scores MP3 baseline and reconstruction against the excerpt with
     sample-accurate alignment (benchmarks.metrics) and writes
     results.json + results.md into --out (default: results/ next to
     this file).

The MP3 baseline is scored from an ffmpeg decode of the same MP3;
the reconstruction is produced by feeding the MP3 file itself to the
CLI, exactly as a user would. (Before 2.0.2 the Linux wheel could not
decode MP3, so older results fed the CLI a decoded WAV instead.)

Requires: ffmpeg on PATH, numpy, soundfile, audioreconstructor CLI.
Sources are licensed or public domain. Sources span classical, jazz,
chiptune/electronic and modern orchestral; still no pop/rock vocals,
stated in the README rather than hidden. Whether any source was in the
model training set is unknown -- treat as not-held-out until proven.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import urllib.request
from datetime import date
from pathlib import Path

try:
    from benchmarks.metrics import compare_files, load_audio, residual_analysis
except ImportError:
    from metrics import compare_files, load_audio, residual_analysis

SOURCES = [
    {
        "id": "goldberg",
        "genre": "classical piano",
        "title": "Bach — Goldberg Variations BWV 988, Aria (Kimiko Ishizaka, piano)",
        "licence": "CC0 1.0",
        "page": "https://commons.wikimedia.org/wiki/File:Goldberg_Variations_BWV_988_01_Aria.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/7/7d/Goldberg_Variations_BWV_988_01_Aria.flac",
        "sha256": "9f09f3add96b887b890d896c188b336db0aad30a3c7820de8913f1ce2aaf644d",
        "source_format": "96 kHz / 24-bit stereo FLAC",
    },
    {
        "id": "mozart40",
        "genre": "classical orchestra",
        "title": "Mozart — Symphony No. 40 in G minor K.550, I. Molto allegro (Musopen Symphony)",
        "licence": "Public domain (Musopen)",
        "page": "https://commons.wikimedia.org/wiki/File:Mozart_-_Symphony_No._40_in_G_minor,_K550_-_I._Molto_allegro_(Musopen_Symphony).flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/a8/Mozart_-_Symphony_No._40_in_G_minor%2C_K550_-_I._Molto_allegro_%28Musopen_Symphony%29.flac",
        "sha256": "e291748465d6a8972b79ea60e075bab56dc845eca48d6abcdc3d49f87144f005",
        "source_format": "48 kHz / 24-bit stereo FLAC",
    },
    {
        "id": "palestrina",
        "genre": "classical choir",
        "title": "Palestrina — Missa Papae Marcelli, I. Kyrie (European Archive Music, choir)",
        "licence": "CC0 1.0",
        "page": "https://commons.wikimedia.org/wiki/File:Missa_Papae_Marcelli_-_I._Kyrie.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/e/e1/Missa_Papae_Marcelli_-_I._Kyrie.flac",
        "sha256": "9701182b8ddcd6172c00a5c67f5866ee3e5e5866298000a8241d815a0daf7380",
        "source_format": "44.1 kHz / 16-bit mono FLAC (duplicated to stereo)",
    },
    {
        "id": "speakeasy",
        "genre": "jazz",
        "title": "Speakeasy (Peeeeet, jazz piano/bass/drums/horns)",
        "licence": "CC BY-SA 4.0",
        "page": "https://commons.wikimedia.org/wiki/File:Speakeasy.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/a1/Speakeasy.flac",
        "sha256": "35c339a64930f03168068b01332cd78cf41f88f2f2368640fe838817936be0f1",
        "source_format": "48 kHz stereo FLAC",
    },
    {
        "id": "drozerix",
        "genre": "chiptune/electronic",
        "title": "Drozerix — 4 RNDD! (chiptune)",
        "licence": "CC0 1.0",
        "page": "https://commons.wikimedia.org/wiki/File:Drozerix_-_4_RNDD!.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/8/8d/Drozerix_-_4_RNDD%21.flac",
        "sha256": "35134532e4bc260d2461c60ed7cdac23cb9a68fc127b844226e2b310138175cc",
        "source_format": "44.1 kHz stereo FLAC",
    },
    {
        "id": "forge",
        "genre": "modern orchestral",
        "title": "Scott Buckley — Song Of The Forge (orchestra/choir)",
        "licence": "CC BY 4.0",
        "page": "https://commons.wikimedia.org/wiki/File:Scott_Buckley_-_Song_Of_The_Forge.oga",
        "url": "https://upload.wikimedia.org/wikipedia/commons/f/f6/Scott_Buckley_-_Song_Of_The_Forge.oga",
        "sha256": "512d888235382823318e22d0ead17c4d5b827377b77ab3b1ee28bf627dbde3ee",
        "source_format": "44.1 kHz stereo FLAC (Ogg container)",
        "filename": "forge.oga",
    },
]
BITRATES = (128, 256, 320)
EXCERPT_START_S = 60
EXCERPT_LEN_S = 30


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(source: dict, workdir: Path) -> Path:
    path = workdir / source.get("filename", f"{source['id']}.flac")
    if not path.exists():
        print(f"Downloading {source['url']}")
        request = urllib.request.Request(
            source["url"],
            headers={"User-Agent": "audioreconstruction-benchmark/1.0"},
        )
        with urllib.request.urlopen(request) as response, open(path, "wb") as out:
            out.write(response.read())
    actual = sha256(path)
    if actual != source["sha256"]:
        raise SystemExit(
            f"SHA-256 mismatch for {path}: {actual} != {source['sha256']}. "
            "Refusing to benchmark unverified audio."
        )
    return path


def log_mlflow(payload: dict, args) -> None:
    """Log one benchmark run to local MLflow: params, per-bitrate delta
    metrics, gate, and results artifacts. Local tracking only."""
    import os

    import mlflow

    if not os.environ.get("MLFLOW_TRACKING_URI"):
        mlflow.set_tracking_uri("sqlite:///mlflow.db")

    mlflow.set_experiment(args.mlflow_experiment)
    with mlflow.start_run():
        mlflow.log_params(
            {
                "reconstruction": payload["method"]["reconstruction"],
                "encoder": payload["method"]["encoder"],
                "excerpt": payload["method"]["excerpt"],
                "tracks": ",".join(s["id"] for s in payload["sources"]),
            }
        )
        for bitrate, d in payload["delta_vs_mp3_baseline"].items():
            for metric, vals in d.items():
                mlflow.log_metric(f"delta_{metric}_{bitrate}k", vals["mean"])
        for bitrate in ("256", "320"):
            mlflow.log_metric(
                f"gate_do_no_harm_{bitrate}k",
                float(payload["gate_do_no_harm_256_320"][bitrate]),
            )
        for row in payload["rows"]:
            tag = f"{row['track']}_{row['bitrate_kbps']}k"
            mlflow.log_metric(
                f"residual_corr_{tag}", row["residual"]["residual_correlation"]
            )
            mlflow.log_metric(
                f"hf_coherence_{tag}", row["residual"]["hf_residual_coherence"]
            )
            mlflow.log_metric(
                f"quiet_delta_{tag}", row["reconstructed"]["quiet_rms_delta_db"]
            )
        mlflow.log_artifact(str(args.out / "results.json"))
        mlflow.log_artifact(str(args.out / "results.md"))
    print("Logged to MLflow experiment", args.mlflow_experiment)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/audio-bench"))
    parser.add_argument("--out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--v2-onnx", type=Path, help="Run promoted v2 on the baseline decode"
    )
    mode.add_argument(
        "--skip-reconstruct",
        action="store_true",
        help="Score existing *_recon.flac files in --workdir/excerpts instead "
        "of running the audioreconstructor CLI.",
    )
    parser.add_argument(
        "--mlflow",
        action="store_true",
        help="Log params/metrics/artifacts to local MLflow (needs mlflow installed).",
    )
    parser.add_argument("--mlflow-experiment", default="audioreconstruction-benchmark")
    args = parser.parse_args()
    if args.out is None:
        args.out = Path(__file__).parent / "results"
        if args.v2_onnx:
            args.out /= "v2"
    excerpts = args.workdir / "excerpts"
    excerpts.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)

    if args.v2_onnx:
        import onnxruntime as ort
        import soundfile as sf
        import torch

        if __package__:
            from .v2 import reconstruct
        else:
            from v2 import reconstruct

        digest = sha256(args.v2_onnx)
        if digest != "aa7445034489b6572a005b1e9164c476e2f43eb3a08fca4edbaf74a8a22d35c2":
            raise ValueError("Expected the promoted soup70-e2-b1 ONNX export")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        session = ort.InferenceSession(
            str(args.v2_onnx), options, providers=["CPUExecutionProvider"]
        )
        cli_version = (
            f"v2 soup70-e2-b1 ONNX Runtime {ort.__version__} CPU, SHA-256 {digest}"
        )
    else:
        cli_version = subprocess.run(
            ["audioreconstructor", "--version"],
            check=False,
            capture_output=True,
            text=True,
        ).stdout.strip()
    ffmpeg_version = subprocess.run(
        ["ffmpeg", "-version"], check=False, capture_output=True, text=True
    ).stdout.splitlines()[0]

    rows = []
    for source in SOURCES:
        src = fetch(source, args.workdir)
        ref = excerpts / f"{source['id']}_ref.wav"
        run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                str(EXCERPT_START_S),
                "-t",
                str(EXCERPT_LEN_S),
                "-i",
                str(src),
                "-ar",
                "44100",
                "-ac",
                "2",
                "-c:a",
                "pcm_f32le",
                str(ref),
            ]
        )
        for bitrate in BITRATES:
            mp3 = excerpts / f"{source['id']}_{bitrate}.mp3"
            decoded = excerpts / f"{source['id']}_{bitrate}_decoded.wav"
            recon = excerpts / f"{source['id']}_{bitrate}_recon.flac"
            run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(ref),
                    "-codec:a",
                    "libmp3lame",
                    "-b:a",
                    f"{bitrate}k",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(mp3),
                ]
            )
            run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(mp3),
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_f32le",
                    str(decoded),
                ]
            )
            if args.v2_onnx:
                recon = excerpts / f"{source['id']}_{bitrate}_v2.wav"
                samples, rate = sf.read(decoded, dtype="float32")
                prediction = reconstruct(torch.from_numpy(samples.T), session)
                sf.write(recon, prediction.T.numpy(), rate, subtype="FLOAT")
            elif not args.skip_reconstruct and not recon.exists():
                run(
                    [
                        "audioreconstructor",
                        "enhance",
                        "--input",
                        str(mp3),
                        "--output",
                        str(recon),
                    ]
                )
            rows.append(
                {
                    "track": source["id"],
                    "bitrate_kbps": bitrate,
                    "genre": source["genre"],
                    "mp3_baseline": compare_files(ref, decoded),
                    "reconstructed": compare_files(ref, recon),
                    "residual": residual_analysis(
                        load_audio(ref), load_audio(decoded), load_audio(recon)
                    ),
                }
            )
            print(
                f"{source['id']} {bitrate}k: "
                f"MP3 SNR {rows[-1]['mp3_baseline']['snr_db']:.2f} dB -> "
                f"recon SNR {rows[-1]['reconstructed']['snr_db']:.2f} dB",
                flush=True,
            )

    summary = {}
    for bitrate in BITRATES:
        subset = [r for r in rows if r["bitrate_kbps"] == bitrate]
        summary[str(bitrate)] = {}
        for side in ("mp3_baseline", "reconstructed"):
            summary[str(bitrate)][side] = {
                metric: {
                    "mean": statistics.mean(r[side][metric] for r in subset),
                    "median": statistics.median(r[side][metric] for r in subset),
                    "stdev": statistics.pstdev([r[side][metric] for r in subset]),
                }
                for metric in ("snr_db", "si_sdr_db", "lsd_db", "lsd_gain_matched_db")
            }
            for band_idx in range(7):
                key = f"band{band_idx}_snr_db"
                values = [
                    r[side]["bands_gain_matched"][band_idx]["band_snr_db"]
                    for r in subset
                ]
                summary[str(bitrate)][side][key] = {
                    "mean": statistics.mean(values),
                    "median": statistics.median(values),
                }
                key = f"band{band_idx}_energy_db"
                values = [
                    r[side]["bands_gain_matched"][band_idx]["deg_vs_ref_energy_db"]
                    for r in subset
                ]
                summary[str(bitrate)][side][key] = {
                    "mean": statistics.mean(values),
                    "median": statistics.median(values),
                }

    delta = {}
    for bitrate in BITRATES:
        subset = [r for r in rows if r["bitrate_kbps"] == bitrate]
        delta[str(bitrate)] = {
            metric: {
                "mean": statistics.mean(
                    r["reconstructed"][metric] - r["mp3_baseline"][metric]
                    for r in subset
                ),
                "per_track": {
                    r["track"]: r["reconstructed"][metric] - r["mp3_baseline"][metric]
                    for r in subset
                },
            }
            for metric in ("snr_db", "si_sdr_db", "lsd_gain_matched_db")
        }
    # Acceptance gate (issue #191): at 256/320k the reconstruction must
    # not be worse than the MP3 baseline (mean SI-SDR delta >= 0).
    gate = {str(b): delta[str(b)]["si_sdr_db"]["mean"] >= 0 for b in (256, 320)}

    payload = {
        "generated": date.today().isoformat(),
        "method": {
            "excerpt": f"{EXCERPT_LEN_S}s starting at {EXCERPT_START_S}s, "
            "44.1 kHz stereo float WAV reference",
            "encoder": "ffmpeg libmp3lame CBR, 44.1 kHz stereo",
            "mp3_decode": "shared ffmpeg float decode, float WAV prediction"
            if args.v2_onnx
            else "baseline scored from ffmpeg decode; reconstruction fed the MP3 file directly",
            "reconstruction": cli_version or "audioreconstructor (version unknown)",
            "ffmpeg": ffmpeg_version,
            "alignment": "FFT cross-correlation, +/-100 ms, before all metrics",
            "metrics": "SNR (no gain adj.), SI-SDR, LSD raw + gain-matched, "
            "per-band energy error + band SNR; see benchmarks/metrics.py",
        },
        "sources": SOURCES,
        "rows": rows,
        "summary_by_bitrate": summary,
        "delta_vs_mp3_baseline": delta,
        "gate_do_no_harm_256_320": gate,
    }
    (args.out / "results.json").write_text(json.dumps(payload, indent=2) + "\n")

    lines = [
        "# Benchmark results — v2 soup70-e2-b1"
        if args.v2_onnx
        else "# Benchmark results",
        "",
        (
            f"Generated {payload['generated']} by `benchmarks/run_benchmark.py`. "
            "See that file for method, sources and licences. "
            "Machine-readable data: `results.json` (same directory)."
        ),
        "",
        (
            "| Track | kbps | MP3 SNR | Recon SNR | MP3 SI-SDR | Recon SI-SDR | "
            "MP3 LSD (gain-matched) | Recon LSD (gain-matched) |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        m, x = r["mp3_baseline"], r["reconstructed"]
        lines.append(
            f"| {r['track']} | {r['bitrate_kbps']} | {m['snr_db']:.2f} | "
            f"{x['snr_db']:.2f} | {m['si_sdr_db']:.2f} | {x['si_sdr_db']:.2f} | "
            f"{m['lsd_gain_matched_db']:.2f} | "
            f"{x['lsd_gain_matched_db']:.2f} |"
        )
    lines += [
        "",
        (
            "SNR/SI-SDR in dB, higher = closer to the lossless excerpt. "
            "LSD is gain-matched (raw LSD is in results.json), in dB, lower = closer. "
            "SNR has no gain adjustment. All values after sample-accurate alignment."
        ),
        "",
    ]
    lines += [
        "",
        "## Delta vs MP3 baseline (reconstruction - MP3, mean over tracks)",
        "",
        "| kbps | SNR delta | SI-SDR delta | LSD delta (gain-matched) |",
        "|---:|---:|---:|---:|",
    ]
    for bitrate in BITRATES:
        d = delta[str(bitrate)]
        lines.append(
            f"| {bitrate} | {d['snr_db']['mean']:+.2f} dB | "
            f"{d['si_sdr_db']['mean']:+.2f} dB | "
            f"{d['lsd_gain_matched_db']['mean']:+.2f} dB |"
        )
    lines += [
        "",
        (
            "Positive SNR/SI-SDR delta = reconstruction closer than the MP3; "
            "negative LSD delta = closer. Do-no-harm gate (mean SI-SDR delta "
            f">= 0 at 256/320k): 256k {'PASS' if gate['256'] else 'FAIL'}, "
            f"320k {'PASS' if gate['320'] else 'FAIL'}."
        ),
        "",
    ]
    (args.out / "results.md").write_text("\n".join(lines))
    print(f"Wrote {args.out / 'results.json'} and {args.out / 'results.md'}")
    if args.mlflow:
        log_mlflow(payload, args)


if __name__ == "__main__":
    main()
