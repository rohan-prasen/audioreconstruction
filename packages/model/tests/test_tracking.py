import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from click.testing import CliRunner
from model.v1.train import main


class TrackingTest(unittest.TestCase):
    def test_failed_run(self):
        try:
            import mlflow
        except ModuleNotFoundError as exc:
            if exc.name != "mlflow":
                raise
            self.skipTest("requires model dev dependencies")

        previous = mlflow.get_tracking_uri()
        self.addCleanup(mlflow.set_tracking_uri, previous)
        with TemporaryDirectory() as tmp, patch("model.tracking.STORE", Path(tmp)):
            with patch(
                "model.v1.train.build_splits", side_effect=ValueError("bad pair")
            ):
                result = CliRunner().invoke(
                    main,
                    [
                        "--track",
                        "--epochs",
                        "3",
                        "--data-lossless",
                        tmp,
                        "--data-lossy",
                        tmp,
                    ],
                )
            self.assertIsInstance(result.exception, ValueError)
            (run,) = mlflow.search_runs(output_format="list")
            self.assertEqual(run.info.status, "FAILED")
            self.assertEqual(run.data.params["epochs"], "3")
            self.assertIn(
                "bad pair",
                mlflow.artifacts.load_text(run.info.artifact_uri + "/error.txt"),
            )
