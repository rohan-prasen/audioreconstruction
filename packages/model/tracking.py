"""Local GAN experiment tracking shared by model versions."""

import logging
import traceback
from contextlib import contextmanager
from pathlib import Path

STORE = Path(__file__).resolve().parent / ".mlflow"


@contextmanager
def gan_run(version: str, name: str):
    import mlflow

    STORE.mkdir(exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{STORE / 'runs.db'}")
    experiment = "audio-reconstruction-gan"
    if mlflow.get_experiment_by_name(experiment) is None:
        mlflow.create_experiment(
            experiment, artifact_location=(STORE / "artifacts").as_uri()
        )
    mlflow.set_experiment(experiment)
    with mlflow.start_run(run_name=name, tags={"model_version": version}):
        try:
            yield mlflow
        except Exception:
            try:
                mlflow.log_text(traceback.format_exc(), "error.txt")
            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not save the training traceback to MLflow"
                )
            raise
