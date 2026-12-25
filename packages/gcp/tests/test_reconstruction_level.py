"""Level preservation: peak-normalised inference must restore input peak."""

import asyncio

import numpy as np
import soundfile as sf
from gcp.model.config import ModelConfig
from gcp.reconstruction import Reconstructor

SR = 44100


class IdentityBatcher:
    async def submit(self, segment):
        return segment


def _reconstructor() -> Reconstructor:
    model = object.__new__(Reconstructor)
    model._cfg = ModelConfig(SR, 4096, 2)
    model._batcher = IdentityBatcher()
    return model


def _write_wav(path, peak: float) -> None:
    t = np.arange(SR // 2) / SR
    left = peak * np.sin(2 * np.pi * 440 * t)
    right = 0.5 * left  # channel balance must survive the round trip
    sf.write(str(path), np.stack([left, right], axis=1).astype(np.float32), SR)


def _round_trip_peak(tmp_path, peak: float) -> tuple[float, float]:
    src = tmp_path / "in.wav"
    dst = tmp_path / "out.flac"
    _write_wav(src, peak)
    asyncio.run(_reconstructor().reconstruct(src, dst, timeout=30, max_duration_s=360))
    data, _ = sf.read(str(dst), dtype="float32", always_2d=True)
    return float(np.abs(data).max()), float(np.abs(data[:, 1]).max())


def test_quiet_input_stays_quiet(tmp_path):
    peak, right_peak = _round_trip_peak(tmp_path, 0.1)
    assert abs(peak - 0.1) < 0.01
    assert abs(right_peak - 0.05) < 0.01


def test_full_scale_input_unchanged(tmp_path):
    peak, _ = _round_trip_peak(tmp_path, 1.0)
    assert abs(peak - 1.0) < 0.01


def test_silence_stays_silent(tmp_path):
    peak, _ = _round_trip_peak(tmp_path, 0.0)
    assert peak == 0.0


def test_segment_returns_original_peak(tmp_path):
    src = tmp_path / "in.wav"
    _write_wav(src, 0.1)
    segments, peak = _reconstructor()._segment(src, 360)
    assert abs(peak - 0.1) < 0.01
    # Segments handed to the model are still peak-normalised.
    assert abs(float(np.abs(segments[0][0]).max()) - 1.0) < 0.01
