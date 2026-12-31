import numpy as np
from benchmarks.metrics import compare, residual_analysis

rng = np.random.default_rng(0)
REF = rng.normal(0, 0.1, (2, 44100 * 6))


def test_identical_is_perfect():
    r = compare(REF, REF.copy())
    assert r["si_sdr_db"] > 60
    assert abs(r["quiet_rms_delta_db"]) < 0.01
    assert r["clipped_samples"] == 0


def test_added_hiss_raises_quiet_floor():
    quiet = REF.copy(); quiet[:, :44100] *= 0.001
    hissy = quiet + rng.normal(0, 0.01, quiet.shape)
    assert compare(quiet, hissy)["quiet_rms_delta_db"] > 3


def test_residual_perfect_and_zero():
    mp3 = REF * 0.9
    assert residual_analysis(REF, mp3, REF.copy())["residual_correlation"] > 0.99
    assert abs(residual_analysis(REF, mp3, mp3.copy())["residual_correlation"]) < 0.01
