import shutil
import subprocess
from pathlib import Path

import pytest
import soundfile as sf
import torch
from click.testing import CliRunner
from model.v2 import evaluate
from model.v2.config import ModelV2Config
from mutagen.flac import FLAC
from mutagen.mp3 import MP3


class Identity(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.cfg = ModelV2Config(segment_length=4096)
        self.weight = torch.nn.Parameter(torch.ones(1))

    def forward(self, x, token):
        assert token.item() == 2
        return x * self.weight * 0.8


@pytest.mark.parametrize("length", [1, 2048, 4096, 13451])
def test_hann_identity_and_peak(length):
    x = torch.rand(2, length) * 2 - 1
    y = evaluate.reconstruct(Identity(), x, 256)
    torch.testing.assert_close(y, x, atol=4e-7, rtol=1e-6)
    torch.testing.assert_close(y.abs().max(), x.abs().max())


def test_silence_and_bad_input():
    x = torch.zeros(2, 1024)
    assert not evaluate.reconstruct(Identity(), x, 256).any()
    x[0, 0] = float("nan")
    with pytest.raises(ValueError):
        evaluate.reconstruct(Identity(), x, 256)


@pytest.mark.parametrize(("cutoff", "rate"), [(16200, 128), (18700, 256), (19800, 320)])
def test_fallback_and_override(monkeypatch, cutoff, rate):
    x = torch.ones(2, 5000)
    cfg = Identity().cfg
    monkeypatch.setattr(
        evaluate, "detect_cutoff_hz", lambda clips, sr: torch.tensor([float(cutoff)])
    )
    assert evaluate.resolve_bitrate(Path("test.wav"), x, cfg) == rate
    assert evaluate.resolve_bitrate(Path("test.mp3"), x, cfg, 128) == 128
    with pytest.raises(ValueError):
        evaluate.resolve_bitrate(Path("test.mp3"), x, cfg, 192)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="requires ffmpeg")
def test_file_roundtrip(tmp_path, monkeypatch):
    source = tmp_path / "source.mp3"
    target = tmp_path / "output.flac"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:duration=0.35",
            "-ac",
            "2",
            "-b:a",
            "256k",
            "-metadata",
            "title=Example",
            "-metadata",
            "track=1/5",
            str(source),
        ],
        check=True,
    )
    assert round(MP3(source).info.bitrate / 1000) == 256
    monkeypatch.setattr(evaluate, "load_generator", lambda path: Identity())
    args = [
        "--checkpoint",
        str(tmp_path),
        "--input",
        str(source),
        "--output",
        str(target),
    ]
    runner = CliRunner()
    result = runner.invoke(evaluate.main, args)
    assert result.exit_code == 0, result.exception
    assert sf.info(target).frames == sf.info(source).frames
    tags = FLAC(target)
    assert tags["title"] == ["Example"] and tags["tracktotal"] == ["5"]
    before = target.read_bytes()
    assert runner.invoke(evaluate.main, args).exit_code != 0
    assert target.read_bytes() == before
