from pathlib import Path

import modal

_API_DIR = Path(__file__).resolve().parent
_CHECKPOINTS_DIR = _API_DIR.parent / "model" / "checkpoints" / "v1"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install_from_requirements(_API_DIR / "requirements.txt")
    .env({"CHECKPOINT_DIR": "/checkpoints/best"})
    .add_local_dir(
        _API_DIR,
        remote_path="/root/api",
        ignore=lambda p: (
            p.name == "modal_app.py"
            or "__pycache__" in p.parts
            or any(part.endswith(".egg-info") for part in p.parts)
            or any(part.startswith(".") for part in p.parts)
        ),
    )
    .add_local_file(
        _CHECKPOINTS_DIR / "best" / "generator.safetensors",
        remote_path="/checkpoints/best/generator.safetensors",
    )
    .add_local_file(
        _CHECKPOINTS_DIR / "best" / "config.json",
        remote_path="/checkpoints/best/config.json",
    )
)

app = modal.App("audioreconstruction")


@app.function(
    image=image,
    gpu="T4",
    cpu=2.0,
    timeout=1800,
    scaledown_window=60,
    min_containers=0,
    max_containers=2,
    memory=8192,
    secrets=[modal.Secret.from_name("azure-blob")],
)
@modal.concurrent(max_inputs=16)
@modal.asgi_app()
def fastapi_app():
    import sys

    sys.path.insert(0, "/root")
    from api.app import app

    return app
