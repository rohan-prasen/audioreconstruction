"""V2 audio super-resolution model package."""

from model.v2.config import DataV2Config, ModelV2Config, TrainV2Config
from model.v2.discriminator import MultiResolutionDiscriminator
from model.v2.generator import GeneratorV2

__all__ = [
    "DataV2Config",
    "GeneratorV2",
    "ModelV2Config",
    "MultiResolutionDiscriminator",
    "TrainV2Config",
]
