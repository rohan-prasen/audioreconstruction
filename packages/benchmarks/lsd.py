"""Log-spectral distance between two audio files, after time alignment.

Usage: python -m benchmarks.lsd reference degraded
Lower is closer; 0 is identical. Computed per channel in dB
(10*log10 power spectra). Values from the previous implementation
(mono mixdown, no alignment, missing factor of 10) are not comparable.
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from benchmarks.metrics import align_pair, load_audio, lsd_db
except ImportError:
    from metrics import align_pair, load_audio, lsd_db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("degraded", type=Path)
    args = parser.parse_args()
    ref, deg, lag = align_pair(load_audio(args.reference), load_audio(args.degraded))
    print(f"LSD: {lsd_db(ref, deg):.2f} dB (aligned lag {lag} samples)")


if __name__ == "__main__":
    main()
