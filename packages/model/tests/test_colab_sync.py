import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from model.colab_sync import sync
from model.tracking import emit, gan_run


@unittest.skipUnless(find_spec("mlflow"), "requires model dev dependencies")
class ColabSyncTest(unittest.TestCase):
    def setUp(self):
        import mlflow

        self.addCleanup(mlflow.set_tracking_uri, mlflow.get_tracking_uri())
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("model.tracking.STORE", Path(tmp)))

    def test_stream(self):
        import mlflow

        output = StringIO()
        with (
            patch.dict("os.environ", {"GAN_COLAB_STREAM": "1"}),
            redirect_stdout(output),
            gan_run("v2", "test") as tracker,
        ):
            tracker.log_params({"path": Path("data")})
            tracker.log_metrics({"loss": 0.25}, step=7)
        lines = output.getvalue().splitlines()
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            sync(lines[:-1], "test")
        sync(lines, "test")
        runs = mlflow.search_runs(output_format="list")
        self.assertEqual({r.info.status for r in runs}, {"FAILED", "FINISHED"})
        for run in runs:
            self.assertEqual(run.data.params["path"], "data")
            self.assertEqual(run.data.tags["model_version"], "v2")
            (metric,) = mlflow.MlflowClient().get_metric_history(
                run.info.run_id, "loss"
            )
            self.assertEqual((metric.value, metric.step), (0.25, 7))

    def test_failed_transfer_marks_run_failed(self):
        import mlflow

        output = StringIO()
        with (
            patch.dict("os.environ", {"GAN_COLAB_STREAM": "1"}),
            redirect_stdout(output),
            gan_run("v1", "test"),
        ):
            emit("checkpoint")
        with (
            patch(
                "model.colab_sync.receive", side_effect=OSError("download interrupted")
            ),
            self.assertRaisesRegex(OSError, "download interrupted"),
        ):
            sync(output.getvalue().splitlines(), "test")
        (run,) = mlflow.search_runs(output_format="list")
        self.assertEqual(run.info.status, "FAILED")

    def test_remote_error(self):
        import mlflow

        output = StringIO()
        with (
            self.assertRaises(ValueError),
            patch.dict("os.environ", {"GAN_COLAB_STREAM": "1"}),
            redirect_stdout(output),
            gan_run("v1", "test"),
        ):
            raise ValueError("bad audio pair")
        with self.assertRaisesRegex(RuntimeError, "bad audio pair"):
            sync(output.getvalue().splitlines(), "test")
        (run,) = mlflow.search_runs(output_format="list")
        self.assertEqual(run.info.status, "FAILED")
        self.assertIn(
            "ValueError: bad audio pair",
            mlflow.artifacts.load_text(run.info.artifact_uri + "/error.txt"),
        )

    def test_multi_run_stream(self):
        import mlflow

        output = StringIO()
        with (
            patch.dict("os.environ", {"GAN_COLAB_STREAM": "1"}),
            redirect_stdout(output),
        ):
            for idx in range(2):
                with gan_run("v2", f"trial-{idx}") as tracker:
                    tracker.log_params({"trial": idx})
                    tracker.log_metrics({"score": float(idx)}, step=1)
        sync(output.getvalue().splitlines(), "test")
        runs = mlflow.search_runs(output_format="list")
        self.assertEqual(len(runs), 2)
        self.assertEqual({r.info.status for r in runs}, {"FINISHED"})
        self.assertEqual({r.data.params["trial"] for r in runs}, {"0", "1"})
