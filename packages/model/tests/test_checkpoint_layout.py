from pathlib import Path

from model.v1 import train as v1
from model.v1.config import CHECKPOINTS_DIR
from model.v2 import colab_run, mlflow_sync, train, train_gan
from model.v2.config import CHECKPOINTS_V2_DIR


def test_promoted_checkpoints_are_separate_from_training_outputs():
    root = Path(__file__).resolve().parents[1] / "checkpoints"
    assert CHECKPOINTS_DIR == root / "v1"
    assert CHECKPOINTS_V2_DIR == root / "v2"
    for version in (CHECKPOINTS_DIR, CHECKPOINTS_V2_DIR):
        assert (version / "best/config.json").is_file()
        assert (version / "best/generator.safetensors").is_file()

    for command, version, option in (
        (v1.main, CHECKPOINTS_DIR, "checkpoint_dir"),
        (train.main, CHECKPOINTS_V2_DIR, "checkpoint_dir"),
        (train_gan.main, CHECKPOINTS_V2_DIR, "checkpoint_dir"),
        (colab_run.train_cmd, CHECKPOINTS_V2_DIR, "backup_dir"),
        (mlflow_sync.main, CHECKPOINTS_V2_DIR, "backup_dir"),
    ):
        default = next(p.default for p in command.params if p.name == option)
        assert default.is_relative_to(version / "runs")
