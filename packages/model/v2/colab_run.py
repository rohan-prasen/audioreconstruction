"""Colab GPU provisioning, resumable parallel FLAC upload, and v2 Conformer job runner."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory

import click

from model.v2.mlflow_sync import execute_on_colab, sync_stream

MAX_SINGLE_UPLOAD_BYTES = 18 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 14 * 1024 * 1024
DEFAULT_GPU_ORDER = ("L4", "A100", "T4")
_EXEC_LOCK = threading.Lock()


def provision_gpu_session(
    session: str,
    *,
    gpu_order: tuple[str, ...] = DEFAULT_GPU_ORDER,
    probe_timeout_s: int = 35,
) -> str:
    """Reuse an existing session or allocate GPU in priority order (L4 -> A100 -> T4)."""
    existing = subprocess.run(
        ["colab", "sessions"], capture_output=True, text=True, check=True
    ).stdout
    if f"[{session}]" in existing:
        click.echo(f"Reusing active Colab session '{session}'.")
        return "EXISTING"

    last_err = ""
    for idx, gpu in enumerate(gpu_order):
        is_last = idx == len(gpu_order) - 1
        timeout = None if is_last else probe_timeout_s
        click.echo(f"Requesting Colab {gpu} GPU for session '{session}'...")
        try:
            proc = subprocess.run(
                ["colab", "new", "-s", session, "--gpu", gpu],
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if proc.returncode == 0:
                click.echo(f"Allocated {gpu} for session '{session}'.")
                return gpu
            last_err = (proc.stderr or proc.stdout).strip()
            click.echo(f"  {gpu} unavailable: {last_err[:160]}")
        except subprocess.TimeoutExpired:
            click.echo(
                f"  {gpu} timed out after {probe_timeout_s}s; trying next GPU..."
            )
            # Clean up any partial assignment if it raced
            subprocess.run(
                ["colab", "stop", "-s", session], check=False, capture_output=True
            )
    raise click.ClickException(f"Could not allocate any Colab GPU: {last_err}")


def colab_exec(session: str, code: str, *, timeout: int = 300) -> str:
    with _EXEC_LOCK:
        proc = subprocess.run(
            ["colab", "exec", "-s", session, "--timeout", str(timeout)],
            check=False,
            input=code,
            capture_output=True,
            text=True,
        )
    if proc.returncode != 0:
        raise RuntimeError(
            f"colab exec failed ({proc.returncode}): {proc.stdout}\n{proc.stderr}"
        )
    return proc.stdout


def sync_code_bundle(session: str, repo_root: Path) -> None:
    """Upload packages/model/ source tree (excluding checkpoints/.mlflow) into /content/repo."""
    model_dir = repo_root / "packages" / "model"
    skip_dirs = {
        ".mlflow",
        "checkpoints",
        "__pycache__",
        ".pytest_cache",
        "graphify-out",
    }

    with TemporaryDirectory() as td:
        bundle = Path(td) / "model_code.tar.gz"
        with tarfile.open(bundle, "w:gz") as tar:
            for path in sorted(model_dir.rglob("*")):
                rel = path.relative_to(model_dir)
                if any(part in skip_dirs for part in rel.parts):
                    continue
                if path.suffix in {".pyc", ".pt", ".safetensors", ".onnx"}:
                    continue
                if path.name in {"log.txt", "output.txt"}:
                    continue
                tar.add(
                    path, arcname=str(Path("packages/model") / rel), recursive=False
                )
        click.echo(f"Uploading code bundle ({bundle.stat().st_size / 1024:.1f} KB)...")
        subprocess.run(
            [
                "colab",
                "upload",
                "-s",
                session,
                str(bundle),
                "/content/model_code.tar.gz",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )

    out = colab_exec(
        session,
        """
import os, shutil, subprocess, tarfile, torch
os.makedirs("/content/repo", exist_ok=True)
if os.path.exists("/content/repo/packages/model"):
    shutil.rmtree("/content/repo/packages/model")
with tarfile.open("/content/model_code.tar.gz", "r:gz") as tf:
    tf.extractall("/content/repo")
os.remove("/content/model_code.tar.gz")
# Install lightweight deps if missing (torch + ffmpeg are preinstalled on Colab)
missing = []
for mod, pkg in [("click", "click"), ("soundfile", "soundfile"), ("safetensors", "safetensors"), ("mutagen", "mutagen")]:
    try:
        __import__(mod)
    except ImportError:
        missing.append(pkg)
if missing:
    subprocess.run(["pip", "install", "-q", *missing], check=True)
gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9 if torch.cuda.is_available() else 0.0
print(f"VM READY: GPU={gpu_name} ({vram_gb:.1f} GB) | CPUs={os.cpu_count()} | torch={torch.__version__} | bf16={torch.cuda.is_bf16_supported() if torch.cuda.is_available() else False}")
""",
    )
    click.echo(out.strip())


def _colab_upload_with_retry(
    session: str, local: Path, remote: str, *, retries: int = 4
) -> None:
    last_err: Exception | None = None
    for attempt in range(retries):
        proc = subprocess.run(
            ["colab", "upload", "-s", session, str(local), remote],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return
        last_err = RuntimeError(
            f"colab upload failed ({proc.returncode}) for {local.name}: "
            f"{(proc.stderr or proc.stdout).strip()[:200]}"
        )
        if attempt + 1 < retries:
            time.sleep(2.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _upload_one_file(session: str, local: Path, remote: str) -> None:
    size = local.stat().st_size
    if size <= MAX_SINGLE_UPLOAD_BYTES:
        _colab_upload_with_retry(session, local, remote)
        return

    # Chunk files > 18 MB so Colab contents API never hits memory or HTTP limits
    tag = hashlib.md5(remote.encode()).hexdigest()[:12]
    chunks: list[str] = []
    with TemporaryDirectory() as td, local.open("rb") as fh:
        idx = 0
        while block := fh.read(UPLOAD_CHUNK_BYTES):
            part_local = Path(td) / f"part_{idx}.bin"
            part_local.write_bytes(block)
            part_remote = f"/content/.upload_{tag}_{idx}.bin"
            _colab_upload_with_retry(session, part_local, part_remote)
            chunks.append(part_remote)
            idx += 1
    colab_exec(
        session,
        f"""
import os
os.makedirs(os.path.dirname({remote!r}), exist_ok=True)
with open({remote!r} + ".tmp", "wb") as out:
    for p in {chunks!r}:
        with open(p, "rb") as inp:
            out.write(inp.read())
        os.remove(p)
os.replace({remote!r} + ".tmp", {remote!r})
""",
    )


def upload_directory_parallel(
    session: str,
    local_dir: Path,
    remote_dir: str,
    *,
    patterns: tuple[str, ...] = ("*.flac", ".track_peaks.json"),
    workers: int = 8,
) -> tuple[int, int]:
    """Resumable parallel upload of matching files from local_dir into remote_dir."""
    files: list[Path] = []
    for pat in patterns:
        files.extend(sorted(local_dir.glob(pat)))
    if not files:
        return 0, 0

    # Check existing remote sizes in one exec call for idempotency
    raw = colab_exec(
        session,
        f"""
import json, os
d = {remote_dir!r}
os.makedirs(d, exist_ok=True)
sizes = {{}}
for name in os.listdir(d):
    p = os.path.join(d, name)
    if os.path.isfile(p):
        sizes[name] = os.path.getsize(p)
print(json.dumps(sizes))
""",
    )
    existing: dict[str, int] = json.loads(raw.strip().splitlines()[-1])
    todo = [f for f in files if existing.get(f.name) != f.stat().st_size]
    skipped = len(files) - len(todo)
    if not todo:
        click.echo(f"  {remote_dir}: all {len(files)} files already present.")
        return 0, skipped

    total_mb = sum(f.stat().st_size for f in todo) / 1e6
    click.echo(
        f"  Uploading {len(todo)}/{len(files)} files ({total_mb:.0f} MB, {skipped} cached) -> {remote_dir} ..."
    )
    t0 = time.monotonic()
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = {
            pool.submit(_upload_one_file, session, f, f"{remote_dir}/{f.name}"): f
            for f in todo
        }
        for fut in as_completed(futs):
            fut.result()
            done += 1
            if done % 25 == 0 or done == len(todo):
                dt = time.monotonic() - t0
                print(
                    f"    [{done}/{len(todo)}] uploaded ({dt:.0f}s elapsed)", flush=True
                )
    return done, skipped


@click.group()
def cli() -> None:
    """Provision Colab GPU, sync lossless corpus, and run tracked v2 Conformer jobs."""


@cli.command("prepare")
@click.option("--session", default="v2-conformer", type=str)
@click.option(
    "--data-root",
    type=click.Path(exists=True, path_type=Path),
    default=Path("/Users/rohanprasenkedari/Projects/audioreconstruction/data"),
)
@click.option("--workers", default=8, type=int)
@click.option("--include-extra/--no-extra", default=True)
@click.option(
    "--gpu", default=None, type=str, help="Force a specific GPU (L4/A100/T4)."
)
def prepare_cmd(
    session: str,
    data_root: Path,
    workers: int,
    include_extra: bool,
    gpu: str | None,
) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    order = (gpu,) if gpu else DEFAULT_GPU_ORDER
    provision_gpu_session(session, gpu_order=order)
    sync_code_bundle(session, repo_root)

    colab_exec(session, "import os; os.makedirs('/content/data', exist_ok=True)")
    for meta_name in ("moisesdb_metadata.json", "extra_metadata.json"):
        meta_path = data_root / meta_name
        if meta_path.is_file():
            _upload_one_file(session, meta_path, f"/content/data/{meta_name}")

    upload_directory_parallel(
        session, data_root / "lossless", "/content/data/lossless", workers=workers
    )
    if include_extra and (data_root / "extra_lossless").is_dir():
        upload_directory_parallel(
            session,
            data_root / "extra_lossless",
            "/content/data/extra_lossless",
            workers=workers,
        )
    click.echo(f"Colab session '{session}' is staged and ready.")


@cli.command("train", context_settings={"ignore_unknown_options": True})
@click.option("--session", default="v2-conformer", type=str)
@click.option(
    "--backup-dir",
    type=click.Path(path_type=Path),
    default=Path(
        "/Users/rohanprasenkedari/Projects/audioreconstruction/data/v2_checkpoints"
    ),
)
@click.argument("train_args", nargs=-1, type=click.UNPROCESSED)
def train_cmd(session: str, backup_dir: Path, train_args: tuple[str, ...]) -> None:
    """Sync code bundle and stream model.v2.train_gan on SESSION into local MLflow."""
    repo_root = Path(__file__).resolve().parents[3]
    sync_code_bundle(session, repo_root)
    sync_stream(
        execute_on_colab(
            session, ["model.v2.train_gan", *train_args], cwd="/content/repo"
        ),
        session,
        checkpoint_backup_root=backup_dir,
    )


if __name__ == "__main__":
    cli()
