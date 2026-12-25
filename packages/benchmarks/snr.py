"""SNR between two audio files, after sample-accurate time alignment.

Usage: python -m benchmarks.snr reference degraded
Higher is closer. No gain adjustment; see si_sdr.py for the gain-free
variant. Always compare against the MP3-input baseline.
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from benchmarks.metrics import align_pair, load_audio, snr_db
except ImportError:
    from metrics import align_pair, load_audio, snr_db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("degraded", type=Path)
    args = parser.parse_args()
    ref, deg, lag = align_pair(load_audio(args.reference), load_audio(args.degraded))
    print(f"SNR: {snr_db(ref, deg):.2f} dB (aligned lag {lag} samples)")


if __name__ == "__main__":
    main()
