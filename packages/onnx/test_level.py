"""Assert-based self-check for level preservation in normalize_audio.

Run: python packages/onnx/test_level.py
"""

import numpy as np

if __package__:
    from audioreconstruction_onnx.inference import normalize_audio
else:
    from inference import normalize_audio


def test_quiet_peak_returned_and_balance_kept():
    waveform = np.array([[0.0, -0.1], [0.0, 0.05]], dtype=np.float32)
    normalized, peak = normalize_audio(waveform)
    assert abs(peak - 0.1) < 1e-6, peak
    assert np.allclose(normalized, [[0.0, -1.0], [0.0, 0.5]])
    # Restoring the peak reproduces the input level exactly.
    assert np.allclose(normalized * peak, waveform)


def test_full_scale_and_silence():
    normalized, peak = normalize_audio(
        np.array([[1.0, -0.5], [0.25, 0.0]], dtype=np.float32)
    )
    assert peak == 1.0
    assert np.allclose(normalized, [[1.0, -0.5], [0.25, 0.0]])

    normalized, peak = normalize_audio(np.zeros((2, 4), dtype=np.float32))
    assert peak == 0.0
    assert not normalized.any()


if __name__ == "__main__":
    test_quiet_peak_returned_and_balance_kept()
    test_full_scale_and_silence()
    print("ALL TESTS PASSED")
