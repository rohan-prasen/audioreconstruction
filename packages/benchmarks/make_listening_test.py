"""Build a blind ABX listening-test kit from benchmark excerpts.

    uv run python -m benchmarks.make_listening_test \
        --excerpts /tmp/audio-bench/excerpts --out /tmp/listening-test

For each track/bitrate it copies the MP3-decoded WAV (A) and the
reconstruction (B) under blind names, plus the lossless reference (X
is one of A/B, chosen per trial), and writes trials.csv for the
listener and answer_key.csv (keep separate until scoring). Score:
fraction correct identifying X; 50% = indistinguishable, and a
preference column records which of A/B sounded better regardless.
No copyrighted audio: excerpts come from run_benchmark sources.
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--excerpts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)

    trials, key = [], []
    recons = sorted(args.excerpts.glob("*_recon.flac"))
    if not recons:
        raise SystemExit(f"no *_recon.flac in {args.excerpts}; run benchmark first")
    for i, recon in enumerate(recons, 1):
        stem = recon.name.removesuffix("_recon.flac")
        decoded = args.excerpts / f"{stem}_decoded.wav"
        ref = args.excerpts / f"{stem.rsplit('_', 1)[0]}_ref.wav"
        if not decoded.exists() or not ref.exists():
            continue
        a_is_mp3 = rng.random() < 0.5
        x_is_a = rng.random() < 0.5
        files = {"A": decoded if a_is_mp3 else recon,
                 "B": recon if a_is_mp3 else decoded}
        for label, src in files.items():
            shutil.copy(src, args.out / f"trial{i:02d}_{label}{src.suffix}")
        x_src = files["A"] if x_is_a else files["B"]
        shutil.copy(x_src, args.out / f"trial{i:02d}_X{x_src.suffix}")
        shutil.copy(ref, args.out / f"trial{i:02d}_reference.wav")
        trials.append({"trial": i, "stem": stem, "x_is_a_or_b": "",
                       "prefer_a_or_b": "", "notes": ""})
        key.append({"trial": i, "stem": stem,
                    "a_is": "mp3" if a_is_mp3 else "recon",
                    "x_is": "A" if x_is_a else "B"})
    for name, rows in (("trials.csv", trials), ("answer_key.csv", key)):
        with open(args.out / name, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (args.out / "README.txt").write_text(
        "Blind ABX: for each trial, X matches either A or B. Fill "
        "x_is_a_or_b and prefer_a_or_b in trials.csv before opening "
        "answer_key.csv. Reference is the lossless excerpt.\n"
    )
    print(f"Wrote {len(trials)} trials to {args.out}")


if __name__ == "__main__":
    main()
