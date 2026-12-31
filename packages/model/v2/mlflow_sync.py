"""HTTP-capable MLflow tracking and verified Colab checkpoint streaming strictly inside v2/."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import click

os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

EXPERIMENT_NAME = "audio-reconstruction-gan"
DEFAULT_TRACKING_URI = "http://127.0.0.1:5051"
PREFIX = "GAN_V2_MLFLOW:"
REMOTE_STAGE_DIR = Path("/content")
CHUNK_BYTES = 16 * 1024 * 1024
CKPT_FILES = (
    "generator.safetensors",
    "ema_generator.safetensors",
    "discriminator.safetensors",
    "training_state.pt",
    "config.json",
)


def emit_event(event: str, **data: object) -> None:
    print(PREFIX + json.dumps({"event": event, **data}, default=str), flush=True)


class ColabStreamTracker:
    @staticmethod
    def log_params(params: dict[str, object]) -> None:
        emit_event("params", params=params)

    @staticmethod
    def log_metrics(metrics: dict[str, float], step: int) -> None:
        emit_event("metrics", metrics=metrics, step=step)

    @staticmethod
    def set_tag(key: str, value: str) -> None:
        emit_event("tag", key=key, value=value)


def stage_checkpoint_chunks(source: Path, kind: str, epoch: int) -> dict[str, object]:
    """Split a 5-file v2 checkpoint into 16 MB SHA-256-verified chunks on Colab /content."""
    present = [name for name in CKPT_FILES if (source / name).is_file()]
    size = sum((source / name).stat().st_size for name in present)
    if shutil.disk_usage(REMOTE_STAGE_DIR).free < 2 * size:
        raise OSError("Insufficient Colab disk space to stage checkpoint safely")

    token = uuid4().hex
    files: dict[str, tuple[int, str]] = {}
    index = 0
    for name in present:
        digest = hashlib.sha256()
        with (source / name).open("rb") as src:
            while block := src.read(CHUNK_BYTES):
                (REMOTE_STAGE_DIR / f"ganv2-{token}-{index}.bin").write_bytes(block)
                digest.update(block)
                index += 1
        files[name] = (index, digest.hexdigest())
    return {"token": token, "kind": kind, "epoch": epoch, "files": files}


def receive_checkpoint_chunks(
    data: dict[str, object],
    session: str,
    local_dir: Path,
    *,
    mlflow_client: object | None = None,
    run_id: str | None = None,
) -> Path:
    """Download, SHA-256 verify, persist locally, and upload a Colab checkpoint to MLflow."""
    kind = str(data["kind"])
    epoch = int(data["epoch"])
    token = str(data["token"])
    files = dict(data["files"])  # type: ignore[arg-type]
    if (
        kind not in ("best", "latest", "final")
        or epoch < 0
        or not re.fullmatch("[a-f0-9]{32}", token)
    ):
        raise ValueError(f"Invalid checkpoint event: {data}")

    local_dir.mkdir(parents=True, exist_ok=True)
    target = local_dir / f"{kind}-{epoch}"
    index = 0
    with TemporaryDirectory(dir=local_dir) as tmp:
        part = Path(tmp) / "chunk"
        ready = Path(tmp) / "ready"
        ready.mkdir()
        for name, spec in files.items():
            end, expected = int(spec[0]), str(spec[1])
            digest = hashlib.sha256()
            with (ready / name).open("wb") as out:
                for i in range(index, end):
                    remote = str(REMOTE_STAGE_DIR / f"ganv2-{token}-{i}.bin")
                    subprocess.run(
                        ["colab", "download", "-s", session, remote, str(part)],
                        check=True,
                        stdout=subprocess.DEVNULL,
                    )
                    block = part.read_bytes()
                    digest.update(block)
                    out.write(block)
            if end <= index or digest.hexdigest() != expected:
                raise ValueError(f"Checkpoint checksum mismatch for {name}")
            index = end
        if target.exists():
            shutil.rmtree(target)
        ready.rename(target)

    # Keep only the latest local copy of each kind
    for old in local_dir.glob(f"{kind}-*"):
        if old != target and old.name.removeprefix(f"{kind}-").isdigit():
            shutil.rmtree(old)

    if mlflow_client is not None and run_id is not None:
        mlflow_client.log_artifacts(
            run_id, str(target), artifact_path=f"checkpoints/{kind}-{epoch}"
        )

    print(f"Verified checkpoint {target}", flush=True)
    for i in range(index):
        remote = str(REMOTE_STAGE_DIR / f"ganv2-{token}-{i}.bin")
        try:
            subprocess.run(
                ["colab", "rm", "-s", session, remote],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        except (subprocess.CalledProcessError, OSError):
            logging.getLogger(__name__).warning(
                "Could not remove staged file %s", remote
            )
    return target


@contextmanager
def v2_mlflow_run(
    run_name: str,
    *,
    version: str = "v2-conformer",
    tags: dict[str, str] | None = None,
    tracking_uri: str | None = None,
):
    """Context manager supporting both live HTTP MLflow (127.0.0.1:5051) and Colab JSON streaming."""
    if os.environ.get("GAN_COLAB_STREAM") == "1":
        emit_event("start", version=version, name=run_name, tags=tags or {})
        try:
            yield ColabStreamTracker
        except Exception:
            emit_event("error", traceback=traceback.format_exc())
            raise
        emit_event("end")
        return

    import mlflow

    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI)
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT_NAME) is None:
        mlflow.create_experiment(EXPERIMENT_NAME)
    mlflow.set_experiment(EXPERIMENT_NAME)
    run_tags = {"model_version": version, **(tags or {})}
    with mlflow.start_run(run_name=run_name, tags=run_tags):
        try:
            yield mlflow
        except Exception:
            try:
                mlflow.log_text(traceback.format_exc(), "error.txt")
            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not save traceback to MLflow"
                )
            raise


def sync_stream(
    lines,
    session: str,
    *,
    checkpoint_backup_root: Path,
    tracking_uri: str | None = None,
) -> list[str]:
    """Consume GAN_V2_MLFLOW lines from Colab and mirror live into MLflow HTTP/SQLite."""
    import mlflow

    run_stack: ExitStack | None = None
    tracker = None
    transfers: ThreadPoolExecutor | None = None
    run_ids: list[str] = []
    client = mlflow.MlflowClient(
        tracking_uri=tracking_uri
        or os.getenv("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI)
    )

    try:
        for line in lines:
            if not line.startswith(PREFIX):
                print(line, end="", flush=True)
                continue
            data = json.loads(line.removeprefix(PREFIX))
            event = data["event"]
            if event == "start" and tracker is None:
                run_stack = ExitStack()
                tracker = run_stack.enter_context(
                    v2_mlflow_run(
                        data["name"],
                        version=data.get("version", "v2-conformer"),
                        tags=data.get("tags"),
                        tracking_uri=tracking_uri,
                    )
                )
                transfers = run_stack.enter_context(ThreadPoolExecutor(max_workers=1))
                tracker.set_tag("colab_session", session)
                run_id = tracker.active_run().info.run_id
                run_ids.append(run_id)
                click.echo(f"MLflow run {run_id}")
            elif tracker is None or run_stack is None or transfers is None:
                raise RuntimeError("Unexpected Colab v2 tracking event before start")
            elif event == "params":
                tracker.log_params(data["params"])
            elif event == "metrics":
                tracker.log_metrics(data["metrics"], step=data["step"])
            elif event == "tag":
                tracker.set_tag(data["key"], data["value"])
            elif event == "checkpoint":
                run_id = tracker.active_run().info.run_id
                dest = checkpoint_backup_root / run_id
                run_stack.callback(
                    transfers.submit(
                        receive_checkpoint_chunks,
                        data,
                        session,
                        dest,
                        mlflow_client=client,
                        run_id=run_id,
                    ).result
                )
            elif event == "error":
                raise RuntimeError(data["traceback"])
            elif event == "end":
                run_stack.close()
                run_stack = None
                tracker = None
                transfers = None
            else:
                raise RuntimeError(f"Unknown Colab v2 tracking event: {event}")
        if tracker is not None or not run_ids:
            raise RuntimeError("Colab v2 tracking stream incomplete")
        return run_ids
    except BaseException:
        if run_stack is not None:
            run_stack.__exit__(*sys.exc_info())
        raise


def execute_on_colab(
    session: str, module_args: list[str], *, cwd: str = "/content/repo"
):
    code = f"""
import os, subprocess, sys
os.chdir({cwd!r})
env = dict(os.environ, GAN_COLAB_STREAM="1", MLFLOW_DISABLE_AGENT_HINT="1")
env["PYTHONPATH"] = os.path.join({cwd!r}, "packages") + os.pathsep + env.get("PYTHONPATH", "")
with subprocess.Popen(
    [sys.executable, "-u", "-m", *{list(module_args)!r}, "--track"],
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
) as job:
    for line in job.stdout:
        print(line, end="", flush=True)
    if job.wait():
        raise SystemExit(job.returncode)
"""
    command = ["colab", "exec", "-s", session, "--timeout", "0"]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(code)
        proc.stdin.close()
        yield from proc.stdout
        if proc.wait():
            raise click.ClickException(f"Colab exited with status {proc.returncode}")


@click.command(context_settings={"ignore_unknown_options": True})
@click.option(
    "--backup-dir",
    type=click.Path(path_type=Path),
    default=Path(
        "/Users/rohanprasenkedari/Projects/audioreconstruction/data/v2_checkpoints"
    ),
)
@click.option("--remote-cwd", default="/content/repo", type=str)
@click.argument("session")
@click.argument("module")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def main(
    backup_dir: Path,
    remote_cwd: str,
    session: str,
    module: str,
    args: tuple[str, ...],
) -> None:
    """Run MODULE on Colab SESSION and mirror live metrics & verified checkpoints into MLflow."""
    sync_stream(
        execute_on_colab(session, [module, *args], cwd=remote_cwd),
        session,
        checkpoint_backup_root=backup_dir,
    )


if __name__ == "__main__":
    main()
