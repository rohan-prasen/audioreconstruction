from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

CHECKPOINTS_V2_DIR = Path(__file__).resolve().parent.parent / "checkpoints" / "v2"


@dataclass(frozen=True)
class ModelV2Config:
    version: str = "v2"
    sample_rate: int = 44100
    segment_length: int = 131072  # ~2.97s at 44.1 kHz
    in_channels: int = 2
    base_channels: int = 32
    channel_multipliers: tuple[int, ...] = (1, 2, 4, 8, 16, 16)
    bottleneck_dilations: tuple[int, ...] = (1, 2, 4, 8)
    kernel_size: int = 7
    decoder_kernel_size: int = 7
    norm_groups: int = 8
    bitrates: tuple[int, ...] = (128, 256, 320)
    cond_dim: int = 64

    def bitrate_to_index(self, bitrate_kbps: int | None) -> int:
        if bitrate_kbps is None or bitrate_kbps not in self.bitrates:
            return 0
        return self.bitrates.index(bitrate_kbps) + 1

    def save(self, path: Path) -> None:
        data = asdict(self)
        data["channel_multipliers"] = list(data["channel_multipliers"])
        data["bottleneck_dilations"] = list(data["bottleneck_dilations"])
        data["bitrates"] = list(data["bitrates"])
        path.write_text(json.dumps(data, indent=2))

    @classmethod
    def load(cls, path: Path) -> ModelV2Config:
        data = json.loads(path.read_text())
        data["channel_multipliers"] = tuple(data["channel_multipliers"])
        data["bottleneck_dilations"] = tuple(data["bottleneck_dilations"])
        data["bitrates"] = tuple(data["bitrates"])
        return cls(**data)


@dataclass(frozen=True)
class TrainV2Config:
    epochs: int = 100
    batch_size: int = 4
    crops_per_track: int = 8
    lr_generator: float = 2e-4
    lr_min: float = 1e-5
    lr_discriminator: float = 1e-4
    adam_betas: tuple[float, float] = (0.8, 0.99)
    grad_clip_norm: float = 1.0
    waveform_l1_weight: float = 100.0
    si_sdr_loss_weight: float = 0.5
    spectral_loss_weight: float = 15.0
    hf_spectral_weight: float = 10.0
    bitrate_dropout: float = 0.1
    adversarial: bool = False
    adv_warmup_epochs: int = 15
    adv_loss_weight: float = 0.1
    feature_match_weight: float = 2.0
    checkpoint_interval: int = 5
    val_interval: int = 1
    val_split: float = 0.2
    num_workers: int = 4
    use_checkpointing: bool = True
    log_interval: int = 50
    seed: int = 42


@dataclass(frozen=True)
class DataV2Config:
    lossless_dir: Path = field(default_factory=lambda: Path("data/lossless"))
    lossy_dir: Path = field(default_factory=lambda: Path("data/lossy"))
    bitrates: tuple[int, ...] = (128, 256, 320)
    metadata_path: Path | None = None

    def resolved_metadata_path(self) -> Path | None:
        if self.metadata_path is not None:
            return self.metadata_path
        candidate = self.lossless_dir.parent / "moisesdb_metadata.json"
        return candidate if candidate.exists() else None
