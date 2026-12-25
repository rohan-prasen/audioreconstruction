"""Scale-invariant SDR between two audio files, after time alignment.

Usage: python -m benchmarks.si_sdr reference degraded
Higher is closer. Gain-free: it does not penalise a pure level change,
so report it next to plain SNR (snr.py), not instead of it.
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from benchmarks.metrics import align_pair, load_audio, si_sdr_db
except ImportError:
    from metrics import align_pair, load_audio, si_sdr_db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("degraded", type=Path)
    args = parser.parse_args()
    ref, deg, lag = align_pair(load_audio(args.reference), load_audio(args.degraded))
    print(f"SI-SDR: {si_sdr_db(ref, deg):.2f} dB (aligned lag {lag} samples)")


if __name__ == "__main__":
    main()
