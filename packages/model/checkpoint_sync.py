"""Transfer completed GAN checkpoints through the Colab contents API."""

import hashlib
import logging
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

FILES = (
    "generator.safetensors",
    "discriminator.safetensors",
    "training_state.pt",
    "config.json",
)
REMOTE = Path("/content")
CHUNK = 16 * 1024 * 1024  # Colab downloads a whole base64-encoded file into memory.


def stage(source: Path, kind: str, epoch: int) -> dict:
    # Leave space for the next remote save even if the launcher disconnects.
    size = sum((source / name).stat().st_size for name in FILES)
    if shutil.disk_usage(REMOTE).free < 2 * size:
        raise OSError("Insufficient Colab disk space to stage checkpoint safely")
    token = uuid4().hex
    files = {}
    index = 0
    for name in FILES:
        digest = hashlib.sha256()
        with (source / name).open("rb") as src:
            while block := src.read(CHUNK):
                (REMOTE / f"gan-{token}-{index}.bin").write_bytes(block)
                digest.update(block)
                index += 1
        files[name] = (index, digest.hexdigest())
    return {"token": token, "kind": kind, "epoch": epoch, "files": files}


def receive(data: dict, session: str, dest: Path) -> None:
    kind, epoch, token = data["kind"], data["epoch"], data["token"]
    if (
        kind not in ("best", "latest", "final")
        or type(epoch) is not int
        or epoch < 0
        or not re.fullmatch("[a-f0-9]{32}", token)
    ):
        raise ValueError("Invalid checkpoint event")

    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"{kind}-{epoch}"
    index = 0
    with TemporaryDirectory(dir=dest.parent) as tmp:
        part = Path(tmp) / "chunk"
        ready = Path(tmp) / "ready"
        ready.mkdir()
        for name in FILES:
            end, expected = data["files"][name]
            digest = hashlib.sha256()
            with (ready / name).open("wb") as output:
                for i in range(index, end):
                    remote = str(REMOTE / f"gan-{token}-{i}.bin")
                    subprocess.run(
                        ["colab", "download", "-s", session, remote, str(part)],
                        check=True,
                        stdout=subprocess.DEVNULL,
                    )
                    block = part.read_bytes()
                    digest.update(block)
                    output.write(block)
            if end <= index or digest.hexdigest() != expected:
                raise ValueError(f"Checkpoint checksum mismatch for {name}")
            index = end
        ready.rename(target)

    for old in dest.glob(f"{kind}-*"):
        if old != target and old.name.removeprefix(f"{kind}-").isdigit():
            shutil.rmtree(old)
    print(f"Verified checkpoint {target}", flush=True)
    for i in range(index):
        remote = str(REMOTE / f"gan-{token}-{i}.bin")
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
