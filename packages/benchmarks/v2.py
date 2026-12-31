"""CPU inference for the promoted 256-frame v2 ONNX graph."""

import math

import torch
from torch.nn.functional import pad


def mid_side(audio):
    left, right = audio
    return torch.stack((left + right, left - right)) * (1 / math.sqrt(2))


def reconstruct(audio, session):
    if (
        audio.ndim != 2
        or audio.shape[0] != 2
        or not audio.numel()
        or not audio.isfinite().all()
    ):
        raise ValueError("Expected finite, nonempty stereo audio")
    peak = audio.abs().max()
    if peak <= 1e-6:
        return audio

    window = torch.hann_window(2048)
    spec = torch.stft(
        mid_side(audio / peak),
        2048,
        512,
        window=window,
        return_complex=True,
        pad_mode="reflect" if audio.size(1) > 1024 else "constant",
    )
    frames = spec.size(-1)
    channels = torch.view_as_real(spec).movedim(-1, 1).flatten(0, 1)
    # Half a window of context on each end keeps Hann weights summing to one.
    padded = pad(channels, (128, 128 + (-frames) % 128))
    output = torch.zeros_like(padded)
    weights = torch.hann_window(256)
    for start in range(0, padded.size(-1) - 255, 128):
        chunk = padded[:, :, start : start + 256]
        prediction = session.run(["spec_out"], {"spec": chunk[None].numpy()})[0]
        output[:, :, start : start + 256].addcmul_(
            torch.from_numpy(prediction[0]), weights
        )

    real, imag = output[:, :, 128 : 128 + frames].reshape(2, 2, 1025, frames).unbind(1)
    ms = torch.istft(
        torch.complex(real, imag), 2048, 512, window=window, length=audio.size(1)
    )
    result = mid_side(ms) * peak
    if not result.isfinite().all():
        raise ValueError("Non-finite reconstruction")
    return result
