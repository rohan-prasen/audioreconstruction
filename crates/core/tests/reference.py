"""Generate small audio fixtures and measure repeat Python CPU conversions."""

import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from audioreconstruction_onnx.inference import convert
from mutagen.flac import FLAC
from mutagen.id3 import (
    APIC,
    COMM,
    ID3,
    TALB,
    TCON,
    TDAT,
    TIME,
    TIT2,
    TPE1,
    TPOS,
    TRCK,
    TYER,
)

ASSETS = Path(__file__).resolve().parents[3] / "packages/onnx/exported"
SEGMENT = 131_072
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwM"
    "CAO+jN1sAAAAASUVORK5CYII="
)


def signal(rate: int, frames: int, channels: int) -> np.ndarray:
    time = np.arange(frames) / rate
    return np.column_stack(
        [
            (0.5 / (index + 1)) * np.sin((index + 1) * 220 * 2 * np.pi * time)
            for index in range(channels)
        ]
    )


def transcode(source: Path, destination: Path, codec: str) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(source),
            "-map_metadata",
            "-1",
            "-c:a",
            codec,
            str(destination),
        ],
        check=True,
    )


def generate(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    fixtures = {
        "exact.wav": (44_100, signal(44_100, SEGMENT, 2)),
        "tail.wav": (44_100, signal(44_100, SEGMENT + 1, 2)),
        "stereo-48k.wav": (48_000, signal(48_000, 2_401, 2)),
        "wide-32k.flac": (32_000, signal(32_000, 1_233, 4)),
        "odd-rate.wav": (47_999, signal(47_999, 911, 1)),
        "silent-mono.wav": (44_100, np.zeros((7, 1))),
    }
    for name, (rate, samples) in fixtures.items():
        sf.write(directory / name, samples, rate, subtype="PCM_16")

    tagged = directory / "tagged.mp3"
    legacy = directory / "id3v1.mp3"
    dated = directory / "id3v23.mp3"
    for path in (tagged, legacy, dated):
        transcode(directory / "stereo-48k.wav", path, "libmp3lame")
    tags = ID3()
    tags.add(TIT2(encoding=3, text="Über test"))
    tags.add(TPE1(encoding=3, text=["First artist", "Second artist"]))
    tags.add(TALB(encoding=3, text="Core fixtures"))
    tags.add(TRCK(encoding=3, text="3/10"))
    tags.add(TPOS(encoding=3, text="1/2"))
    tags.add(COMM(encoding=3, lang="eng", desc="notes", text="fixture comment"))
    tags.add(APIC(encoding=3, mime="image/png", type=4, desc="back", data=PNG))
    tags.add(APIC(encoding=3, mime="image/png", type=3, desc="front", data=PNG))
    tags.save(tagged, v1=0)
    older = ID3()
    older.add(TCON(encoding=0, text="(17)(174)Rock"))
    older.add(TYER(encoding=0, text="2000"))
    older.add(TDAT(encoding=0, text="1809"))
    older.add(TIME(encoding=0, text="0459"))
    older.save(dated, v1=0, v2_version=3)

    ID3().delete(legacy, delete_v1=True, delete_v2=True)
    with legacy.open("ab") as handle:
        handle.write(b"TAG")
        for text, size in [
            (b"Title", 30),
            (b"Artist", 30),
            (b"Album", 30),
            (b"1999", 4),
            (b"Comment", 30),
        ]:
            handle.write(text.ljust(size, b"\0"))
        handle.write(b"\xff")

    for name, subtype in [("vorbis.ogg", "VORBIS"), ("opus.opus", "OPUS")]:
        sf.write(
            directory / name,
            fixtures["stereo-48k.wav"][1],
            48_000,
            format="OGG",
            subtype=subtype,
        )
    for name in ("aac.aac", "aac.m4a"):
        transcode(directory / "stereo-48k.wav", directory / name, "aac")
    return [
        directory / name
        for name in (
            *fixtures,
            tagged.name,
            legacy.name,
            dated.name,
            "vorbis.ogg",
            "opus.opus",
        )
    ]


def measure(source: Path, first: Path, repeat: Path) -> dict:
    for destination in (first, repeat):
        convert(
            ASSETS / "model.onnx", ASSETS / "config.json", source, destination, "cpu"
        )
    baseline, rate = sf.read(first, dtype="int16", always_2d=True)
    second, second_rate = sf.read(repeat, dtype="int16", always_2d=True)
    assert (baseline.shape, rate) == (second.shape, second_rate)
    difference = baseline.astype(np.int32) - second
    flac = FLAC(first)
    info = sf.info(source)
    return {
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "input": [info.frames, info.channels, info.samplerate],
        "output": [*baseline.shape, rate],
        "subtype": sf.info(first).subtype,
        "repeat_max": int(np.abs(difference).max()),
        "repeat_rms": float(np.sqrt(np.mean(difference.astype(np.float64) ** 2))),
        "tags": dict(flac.tags or {}),
        "pictures": [
            [int(p.type), p.mime, p.desc, hashlib.sha256(p.data).hexdigest()]
            for p in flac.pictures
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--compare", action="store_true", help="compare existing Rust outputs"
    )
    args = parser.parse_args()
    directory = args.directory
    if args.compare:
        compare(directory)
        return
    sources = generate(directory / "input")
    for run in ("reference", "repeat"):
        (directory / run).mkdir(exist_ok=True)
    report = {}
    for source in sources:
        report[source.name] = measure(
            source,
            directory / "reference" / f"{source.name}.flac",
            directory / "repeat" / f"{source.name}.flac",
        )
    for name in ("aac.aac", "aac.m4a"):
        try:
            info = sf.info(directory / "input" / name)
            report[name] = {
                "decodes": True,
                "input": [info.frames, info.channels, info.samplerate],
            }
        except sf.LibsndfileError:
            report[name] = {"decodes": False}
    (directory / "reference.json").write_text(json.dumps(report, indent=2) + "\n")


def compare(directory: Path) -> None:
    report = json.loads((directory / "reference.json").read_text())
    for name, expected in report.items():
        if "output" not in expected:
            continue
        reference, rate = sf.read(
            directory / "reference" / f"{name}.flac", dtype="int16", always_2d=True
        )
        path = directory / "rust" / f"{name}.flac"
        actual, actual_rate = sf.read(path, dtype="int16", always_2d=True)
        assert (
            [*actual.shape, actual_rate]
            == expected["output"]
            == [*reference.shape, rate]
        ), name
        assert sf.info(path).subtype == expected["subtype"], name
        difference = actual.astype(np.float64) - reference
        maximum = int(np.abs(difference).max())
        rms = float(np.sqrt(np.mean(difference**2)))
        budget = (0, 0.0) if expected["input"][2] == rate else (1, 0.125)
        assert maximum <= budget[0] and rms <= budget[1], (name, maximum, rms)
        flac = FLAC(path)
        assert dict(flac.tags or {}) == expected["tags"], (name, flac.tags)
        pictures = [
            [int(p.type), p.mime, p.desc, hashlib.sha256(p.data).hexdigest()]
            for p in flac.pictures
        ]
        assert pictures == expected["pictures"], (name, pictures)
        print(
            f"{name}: {len(actual)} frames, PCM max {maximum}, RMS {rms:.6f}, metadata matches"
        )


if __name__ == "__main__":
    main()
