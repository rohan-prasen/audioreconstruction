"""Reproduce the README benchmark end to end.

    uv run python -m benchmarks.run_benchmark --workdir /tmp/audio-bench

What it does, for each rights-cleared source below:
  1. downloads the lossless source from Wikimedia Commons and verifies
     its SHA-256 (skipped if already present in --workdir),
  2. cuts a fixed 30 s excerpt starting at 1:00, resampled to
     44.1 kHz stereo (the mono Palestrina recording is duplicated to
     both channels by ffmpeg's -ac 2),
  3. encodes MP3 with ffmpeg/libmp3lame CBR at 128/256/320 kbps and
     decodes it back to WAV with ffmpeg,
  4. reconstructs the decoded WAV with the published
     `audioreconstructor` CLI (must be on PATH; run
     `audioreconstructor setup` once first),
  5. scores MP3 baseline and reconstruction against the excerpt with
     sample-accurate alignment (benchmarks.metrics) and writes
     results.json + results.md into --out (default: results/ next to
     this file).

Why decode MP3 to WAV before reconstructing? The audioreconstructor
2.0.1 Linux wheel bundles libsndfile 1.0.28, which cannot decode MP3
at all, so `enhance song.mp3` fails on Linux (fixed in 2.0.2, which
bundles libsndfile 1.2.2; the WAV feed keeps results comparable). Feeding the ffmpeg-decoded
WAV gives the model the same samples a correct MP3 decoder would
produce (ffmpeg's decoder applies the LAME gapless trim; remaining
offset is removed by alignment before scoring). On platforms where MP3
input works, results should match to within decoder rounding.

Requires: ffmpeg on PATH, numpy, soundfile, audioreconstructor CLI.
No copyrighted audio is used. All three sources are classical; that is
a real limitation of this benchmark (no pop/jazz/electronic material),
stated in the README rather than hidden.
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
    from benchmarks.metrics import compare_files
except ImportError:
    from metrics import compare_files

SOURCES = [
    {
        "id": "goldberg",
        "title": "Bach — Goldberg Variations BWV 988, Aria (Kimiko Ishizaka, piano)",
        "licence": "CC0 1.0",
        "page": "https://commons.wikimedia.org/wiki/File:Goldberg_Variations_BWV_988_01_Aria.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/7/7d/Goldberg_Variations_BWV_988_01_Aria.flac",
        "sha256": "9f09f3add96b887b890d896c188b336db0aad30a3c7820de8913f1ce2aaf644d",
        "source_format": "96 kHz / 24-bit stereo FLAC",
    },
    {
        "id": "mozart40",
        "title": "Mozart — Symphony No. 40 in G minor K.550, I. Molto allegro (Musopen Symphony)",
        "licence": "Public domain (Musopen)",
        "page": "https://commons.wikimedia.org/wiki/File:Mozart_-_Symphony_No._40_in_G_minor,_K550_-_I._Molto_allegro_(Musopen_Symphony).flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/a8/Mozart_-_Symphony_No._40_in_G_minor%2C_K550_-_I._Molto_allegro_%28Musopen_Symphony%29.flac",
        "sha256": "e291748465d6a8972b79ea60e075bab56dc845eca48d6abcdc3d49f87144f005",
        "source_format": "48 kHz / 24-bit stereo FLAC",
    },
    {
        "id": "palestrina",
        "title": "Palestrina — Missa Papae Marcelli, I. Kyrie (European Archive Music, choir)",
        "licence": "CC0 1.0",
        "page": "https://commons.wikimedia.org/wiki/File:Missa_Papae_Marcelli_-_I._Kyrie.flac",
        "url": "https://upload.wikimedia.org/wikipedia/commons/e/e1/Missa_Papae_Marcelli_-_I._Kyrie.flac",
        "sha256": "9701182b8ddcd6172c00a5c67f5866ee3e5e5866298000a8241d815a0daf7380",
        "source_format": "44.1 kHz / 16-bit mono FLAC (duplicated to stereo)",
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
    path = workdir / f"{source['id']}.flac"
    if not path.exists():
        print(f"Downloading {source['url']}")
        urllib.request.urlretrieve(source["url"], path)
    actual = sha256(path)
    if actual != source["sha256"]:
        raise SystemExit(
            f"SHA-256 mismatch for {path}: {actual} != {source['sha256']}. "
            "Refusing to benchmark unverified audio."
        )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/audio-bench"))
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "results")
    parser.add_argument(
        "--skip-reconstruct",
        action="store_true",
        help="Score existing *_recon.flac files in --workdir/excerpts instead "
        "of running the audioreconstructor CLI.",
    )
    args = parser.parse_args()
    excerpts = args.workdir / "excerpts"
    excerpts.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)

    cli_version = subprocess.run(
        ["audioreconstructor", "--version"], check=False, capture_output=True, text=True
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
            if not args.skip_reconstruct:
                run(
                    [
                        "audioreconstructor",
                        "enhance",
                        "--input",
                        str(decoded),
                        "--output",
                        str(recon),
                    ]
                )
            rows.append(
                {
                    "track": source["id"],
                    "bitrate_kbps": bitrate,
                    "mp3_baseline": compare_files(ref, decoded),
                    "reconstructed": compare_files(ref, recon),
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
                }
                for metric in ("snr_db", "si_sdr_db", "lsd_db", "lsd_gain_matched_db")
            }
            for band_idx in range(4):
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

    payload = {
        "generated": date.today().isoformat(),
        "method": {
            "excerpt": f"{EXCERPT_LEN_S}s starting at {EXCERPT_START_S}s, "
            "44.1 kHz stereo float WAV reference",
            "encoder": "ffmpeg libmp3lame CBR, 44.1 kHz stereo",
            "mp3_decode": "ffmpeg to float WAV (see module docstring for why)",
            "reconstruction": cli_version or "audioreconstructor (version unknown)",
            "ffmpeg": ffmpeg_version,
            "alignment": "FFT cross-correlation, +/-100 ms, before all metrics",
            "metrics": "SNR (no gain adj.), SI-SDR, LSD raw + gain-matched, "
            "per-band energy error + band SNR; see benchmarks/metrics.py",
        },
        "sources": SOURCES,
        "rows": rows,
        "summary_by_bitrate": summary,
    }
    (args.out / "results.json").write_text(json.dumps(payload, indent=2) + "\n")

    lines = [
        "# Benchmark results",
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
    (args.out / "results.md").write_text("\n".join(lines))
    print(f"Wrote {args.out / 'results.json'} and {args.out / 'results.md'}")


if __name__ == "__main__":
    main()
