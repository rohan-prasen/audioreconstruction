import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelConfig:
    sample_rate: int
    segment_length: int
    in_channels: int

    @classmethod
    def load(cls, path: Path) -> "ModelConfig":
        data = json.loads(path.read_text())
        config = cls(
            sample_rate=data["sample_rate"],
            segment_length=data["segment_length"],
            in_channels=data["in_channels"],
        )
        if any(type(value) is not int or value <= 0 for value in vars(config).values()):
            raise ValueError(
                "Model audio configuration must contain positive integers."
            )
        return config
