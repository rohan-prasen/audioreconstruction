from pathlib import Path

import modal

_API_DIR = Path(__file__).resolve().parent
_MODEL_DIR = _API_DIR / "model-assets"

image = (
    modal.Image.from_registry(
        "nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04", add_python="3.12"
    )
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install_from_requirements(_API_DIR / "requirements.txt")
    .env({"MODEL_PATH": "/opt/model/model.onnx"})
    .add_local_dir(
        _API_DIR / "src" / "gcp",
        remote_path="/root/gcp",
        ignore=lambda p: (
            p.name == "modal_app.py"
            or any(part in {"model-assets", "tests"} for part in p.parts)
            or "__pycache__" in p.parts
            or any(part.endswith(".egg-info") for part in p.parts)
            or any(part.startswith(".") for part in p.parts)
        ),
    )
    .add_local_file(
        _MODEL_DIR / "model.onnx",
        remote_path="/opt/model/model.onnx",
    )
    .add_local_file(
        _MODEL_DIR / "config.json",
        remote_path="/opt/model/config.json",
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
    from gcp.app import app

    return app
