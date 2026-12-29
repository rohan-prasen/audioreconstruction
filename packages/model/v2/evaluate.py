"""Full-song inference for the v2 stereo reconstruction model."""

from pathlib import Path
from tempfile import TemporaryDirectory

import click
import soundfile as sf
import torch
from mutagen.flac import FLAC, Picture
from mutagen.mp3 import MP3, BitrateMode
from safetensors.torch import load_file

from model.v2.config import ModelV2Config
from model.v2.dataset import load_audio_segment
from model.v2.generator import GeneratorV2, detect_cutoff_hz


def load_generator(checkpoint: Path) -> GeneratorV2:
    cfg = ModelV2Config.load(checkpoint / "config.json")
    model = GeneratorV2(cfg)
    model.load_state_dict(load_file(checkpoint / "generator.safetensors"))
    device = (
        "cuda"
        if torch.cuda.is_available()
        else "mps"
        if torch.backends.mps.is_available()
        else "cpu"
    )
    return model.eval().to(device)


def resolve_bitrate(
    path: Path, audio: torch.Tensor, cfg: ModelV2Config, override: int | None = None
) -> int:
    if override is not None:
        if override not in cfg.bitrates:
            raise ValueError(f"Unsupported bitrate: {override}")
        return override
    if path.suffix.lower() == ".mp3":
        info = MP3(path).info
        rate = round(info.bitrate / 1000)
        if (
            info.bitrate_mode not in (BitrateMode.VBR, BitrateMode.ABR)
            and rate in cfg.bitrates
        ):
            return rate
    # Use one token for the song so adjacent windows agree on conditioning.
    n = cfg.segment_length
    starts = torch.linspace(0, max(0, audio.size(-1) - n), 7).long().unique()
    clips = torch.stack([audio[:, i : i + n] for i in starts])
    clips = clips[clips.abs().amax((1, 2)) > 1e-6]
    if not len(clips) or clips.size(-1) < 4:
        return max(cfg.bitrates)
    cutoff = detect_cutoff_hz(clips, cfg.sample_rate).median().item()
    centers = {128: 16200, 256: 18900, 320: 19500}
    return min(cfg.bitrates, key=lambda rate: abs(centers[rate] - cutoff))


@torch.inference_mode()
def reconstruct(model: GeneratorV2, audio: torch.Tensor, bitrate: int) -> torch.Tensor:
    """Overlap-add on CPU with half a window of context at both boundaries."""
    cfg = model.cfg
    if (
        audio.ndim != 2
        or audio.size(0) != cfg.in_channels
        or not audio.size(1)
        or not torch.isfinite(audio).all()
    ):
        raise ValueError("Expected finite, nonempty stereo audio")
    if bitrate not in cfg.bitrates:
        raise ValueError(f"Unsupported bitrate: {bitrate}")
    device = next(model.parameters()).device
    token = torch.tensor([cfg.bitrate_to_index(bitrate)], device=device)
    n = cfg.segment_length
    if n < 2 or n % 2:
        raise ValueError("Hann overlap requires an even segment length")
    hop = n // 2
    length = audio.size(-1)
    padded = torch.nn.functional.pad(audio, (hop, hop + (-length) % hop))
    result = torch.zeros_like(padded)
    window = torch.hann_window(n)
    for start in range(0, padded.size(-1) - n + 1, hop):
        clip = padded[:, start : start + n]
        peak = clip.abs().max()
        if peak <= 1e-6:
            output = clip
        else:
            output = model((clip / peak).unsqueeze(0).to(device), token)[0].cpu() * peak
        result[:, start : start + n].addcmul_(output, window)
    result = result[:, hop : hop + length]
    peak = result.abs().max()
    if not torch.isfinite(peak) or (peak == 0 and audio.abs().max() > 0):
        raise ValueError("Invalid generator output")
    if peak:
        result *= audio.abs().max() / peak
    return result


def copy_tags(source: Path, target: Path) -> None:
    tags = MP3(source).tags
    if not tags:
        return
    flac = FLAC(target)
    fields = {
        "TIT2": "title",
        "TPE1": "artist",
        "TPE2": "albumartist",
        "TALB": "album",
        "TCON": "genre",
        "TDRC": "date",
        "TCOM": "composer",
        "TCOP": "copyright",
        "TSRC": "isrc",
        "COMM": "comment",
        "USLT": "lyrics",
    }
    for frame, key in fields.items():
        values = [
            str(value)
            for tag in tags.getall(frame)
            for value in ([tag.text] if isinstance(tag.text, str) else tag.text)
        ]
        if values:
            flac[key] = values
    for frame, key in (("TRCK", "track"), ("TPOS", "disc")):
        if frame in tags:
            number, _, total = str(tags[frame]).partition("/")
            flac[key + "number"] = number
            if total:
                flac[key + "total"] = total
    for tag in tags.getall("APIC"):
        picture = Picture()
        picture.data, picture.mime, picture.type, picture.desc = (
            tag.data,
            tag.mime,
            tag.type,
            tag.desc,
        )
        flac.add_picture(picture)
    flac.save()


@click.command()
@click.option(
    "--checkpoint",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
)
@click.option(
    "--input",
    "source",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
)
@click.option("--output", type=click.Path(path_type=Path), required=True)
@click.option("--bitrate", type=int)
def main(checkpoint: Path, source: Path, output: Path, bitrate: int | None) -> None:
    if output.suffix.lower() != ".flac" or output.exists():
        raise click.ClickException("Choose a new .flac output path")
    model = load_generator(checkpoint)
    audio = load_audio_segment(source, 0, -1, model.cfg.sample_rate)
    rate = resolve_bitrate(source, audio, model.cfg, bitrate)
    result = reconstruct(model, audio, rate)
    if result.abs().max() > 1:
        click.echo(
            "Decoded peak exceeds full scale. Attenuating to prevent FLAC clipping.",
            err=True,
        )
        result /= result.abs().max()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / "output.flac"
        sf.write(path, result.T.numpy(), model.cfg.sample_rate, subtype="PCM_24")
        if source.suffix.lower() == ".mp3":
            copy_tags(source, path)
        output.hardlink_to(path)
    click.echo(f"{rate} kbps → {output}")


if __name__ == "__main__":
    main()
