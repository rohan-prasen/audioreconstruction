from unittest.mock import Mock

import pytest

torch = pytest.importorskip("torch")

from benchmarks.v2 import reconstruct


class Identity:
    def run(self, outputs, inputs):
        assert outputs == ["spec_out"]
        assert inputs["spec"].shape == (1, 4, 1025, 256)
        return [inputs["spec"]]


def test_overlap_round_trip():
    audio = torch.randn(2, 132301) * 0.1
    torch.testing.assert_close(reconstruct(audio, Identity()), audio, atol=1e-6, rtol=0)


def test_silence_bypasses_inference():
    silence = torch.zeros(2, 4000)
    assert torch.equal(reconstruct(silence, None), silence)


def test_nonfinite_audio_rejected():
    with pytest.raises(ValueError):
        reconstruct(torch.full((2, 4000), torch.nan), None)


def test_onnx_channel_order_and_peak_normalization():
    audio = torch.randn(2, 4096) * 0.1
    left, right = audio / audio.abs().max()
    mid = (left + right) / 2**0.5
    side = (left - right) / 2**0.5
    m, s = torch.stft(
        torch.stack([mid, side]),
        2048,
        512,
        window=torch.hann_window(2048),
        return_complex=True,
    )
    expected = torch.stack([m.real, m.imag, s.real, s.imag])

    session = Mock(wraps=Identity())
    reconstruct(audio, session)
    first = session.run.call_args_list[0].args[1]["spec"]
    actual = torch.from_numpy(first[0, :, :, 128 : 128 + m.size(1)])
    torch.testing.assert_close(actual, expected, atol=1e-5, rtol=1e-5)
