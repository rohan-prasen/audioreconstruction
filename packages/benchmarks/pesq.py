"""PESQ between two audio files -- SPEECH metric, supplementary only.

Usage: python -m benchmarks.pesq reference degraded [--mode wb]

PESQ (ITU-T P.862) models perceived quality of *speech* through a
telephone-like channel: 8 kHz (nb) or 16 kHz (wb) mono, score range
-0.5..4.5. It discards everything above 8 kHz, which is exactly the
region this project tries to estimate, and it was never validated on
music. It is therefore NOT used in the README benchmark. It remains
here for speech experiments, now with time alignment before scoring
and length-weighted chunk averaging. Requires the optional `pesq`
package: pip install 'audioreconstruction-benchmarks[pesq]'
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

try:
    from benchmarks.metrics import _resample_fft, align_pair, load_audio
except ImportError:
    from metrics import _resample_fft, align_pair, load_audio

_PESQ_SR = {"nb": 8000, "wb": 16000}
_CHUNK_SECONDS = 10


def compute_pesq(ref_path: Path, deg_path: Path, mode: str) -> float:
    try:
        from pesq import pesq as _pesq
    except ImportError:
        print(
            "The optional 'pesq' package is not installed. "
            "Install it with: pip install pesq",
            file=sys.stderr,
        )
        sys.exit(2)
    target_sr = _PESQ_SR[mode]
    # Align at 44.1 kHz first, then mono-mix and resample for PESQ.
    ref, deg, _lag = align_pair(load_audio(ref_path), load_audio(deg_path))
    ref_mono = _resample_fft(ref.mean(axis=0, keepdims=True), 44100, target_sr)[0]
    deg_mono = _resample_fft(deg.mean(axis=0, keepdims=True), 44100, target_sr)[0]
    length = min(len(ref_mono), len(deg_mono))
    ref_mono, deg_mono = ref_mono[:length], deg_mono[:length]
    peak = max(float(np.abs(ref_mono).max()), float(np.abs(deg_mono).max()), 1e-8)
    ref_mono = (ref_mono / peak).astype(np.float32)
    deg_mono = (deg_mono / peak).astype(np.float32)

    chunk = _CHUNK_SECONDS * target_sr
    weighted_sum, total = 0.0, 0
    for start in range(0, length, chunk):
        end = min(start + chunk, length)
        if end - start < target_sr // 4:
            continue
        try:
            score = _pesq(
                target_sr,
                np.ascontiguousarray(ref_mono[start:end]),
                np.ascontiguousarray(deg_mono[start:end]),
                mode,
            )
        except Exception as exc:  # noqa: BLE001 - report and skip unscorable chunk
            print(f"[warn] chunk {start // target_sr}s skipped: {exc}", file=sys.stderr)
            continue
        weighted_sum += score * (end - start)
        total += end - start
    if total == 0:
        raise RuntimeError("No valid chunks produced a PESQ score.")
    return weighted_sum / total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("degraded", type=Path)
    parser.add_argument("--mode", choices=["nb", "wb"], default="wb")
    args = parser.parse_args()
    print(
        "Warning: PESQ is a speech metric (16 kHz mono max) and is not "
        "meaningful as a music-quality headline.",
        file=sys.stderr,
    )
    score = compute_pesq(args.reference, args.degraded, args.mode)
    print(f"PESQ ({args.mode}): {score:.4f}  (range -0.5..4.5)")


if __name__ == "__main__":
    main()
