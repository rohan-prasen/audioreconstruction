"""Compare an original against a reconstruction, with time alignment.

Usage: python -m benchmarks.eval_flac original.flac reconstructed.flac

Reports SNR, SI-SDR, log-spectral distance and per-band error. There are
deliberately no "high fidelity / near-identical" verdicts: run eval_mp3
on the MP3 the reconstruction started from and compare the two reports.
A reconstruction only improves a metric if it beats that MP3 baseline.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from benchmarks.metrics import compare_files, format_report
except ImportError:  # run as a loose script inside packages/benchmarks/
    from metrics import compare_files, format_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare an original FLAC against a reconstructed FLAC"
    )
    parser.add_argument("original", type=Path)
    parser.add_argument("reconstructed", type=Path)
    args = parser.parse_args()
    for path in (args.original, args.reconstructed):
        if not path.exists():
            print(f"File not found: {path}", file=sys.stderr)
            sys.exit(1)
    result = compare_files(args.original, args.reconstructed)
    print(format_report(f"{args.reconstructed} vs {args.original}", result))


if __name__ == "__main__":
    main()
