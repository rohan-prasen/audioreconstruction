"""Compare a reference against an MP3: the baseline every reconstruction
must beat. Usage: python -m benchmarks.eval_mp3 reference.flac input.mp3

The MP3 is time-aligned to the reference first (encoder delay removed),
so these numbers are directly comparable with eval_flac output for a
reconstruction made from the same MP3. If your libsndfile cannot decode
MP3, decode first: ffmpeg -i input.mp3 input.wav
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from benchmarks.metrics import compare_files, format_report
except ImportError:
    from metrics import compare_files, format_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare a reference FLAC against a lossy MP3 (baseline)"
    )
    parser.add_argument("flac", type=Path, help="Reference (lossless) file")
    parser.add_argument("mp3", type=Path, help="MP3 (or decoded WAV) being tested")
    args = parser.parse_args()
    for path in (args.flac, args.mp3):
        if not path.exists():
            print(f"File not found: {path}", file=sys.stderr)
            sys.exit(1)
    result = compare_files(args.flac, args.mp3)
    print(format_report(f"{args.mp3} vs {args.flac} (MP3 baseline)", result))


if __name__ == "__main__":
    main()
