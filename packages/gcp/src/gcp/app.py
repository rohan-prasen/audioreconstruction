from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from .blob_storage import AzureBlobBackend
from .model.config import ModelConfig
from .model.runtime import load_session
from .reconstruction import AudioRejected, Reconstructor
from .uploads import (
    InvalidUploadName,
    StorageUnavailable,
    UploadNotFound,
    UploadStore,
    UploadTooLarge,
)

_IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


class _ISTFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        return dt.datetime.fromtimestamp(record.created, tz=_IST).strftime(
            datefmt or "%Y-%m-%d %H:%M:%S"
        )


_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(
    _ISTFormatter(
        fmt="%(asctime)s IST | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
)
logging.root.handlers.clear()
logging.root.addHandler(_handler)
logging.root.setLevel(logging.INFO)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

logger = logging.getLogger("audioreconstruction")


uploads = UploadStore(AzureBlobBackend())
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[2] / "model-assets" / "model.onnx"
INFERENCE_TIMEOUT = 180

# Comma-separated. Defaults to production only; set in dev to add localhost.
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS", "https://audioreconstruction.vercel.app"
    ).split(",")
    if o.strip()
]


class ServeRequest(BaseModel):
    blobName: str
    filename: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("===== Startup | PID=%d =====", os.getpid())
    app.state.reconstructor = None
    reconstructor = None
    try:
        t0 = time.monotonic()
        model_path = Path(os.getenv("MODEL_PATH") or DEFAULT_MODEL_PATH)
        config_path = Path(
            os.getenv("CONFIG_PATH") or model_path.with_name("config.json")
        )
        cfg = ModelConfig.load(config_path)
        session = load_session(
            model_path, cfg, require_cuda=os.getenv("REQUIRE_CUDA") == "1"
        )
        reconstructor = Reconstructor(session, cfg)
        await reconstructor.start()

        logger.info(
            "Model ready in %.1fs | providers=%s",
            time.monotonic() - t0,
            session.get_providers(),
        )
    except Exception:
        logger.exception("Startup failed")
        if reconstructor is not None:
            await reconstructor.stop()
            reconstructor = None
    else:
        app.state.reconstructor = reconstructor

    try:
        yield
    finally:
        app.state.reconstructor = None
        if reconstructor is not None:
            await reconstructor.stop()
        logger.info("===== Shutdown =====")


app = FastAPI(title="Audio Reconstruction", version="1.3.0", lifespan=lifespan)

limiter = Limiter(key_func=get_remote_address)

app.state.limiter = limiter

app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "HEAD", "POST"],
    allow_headers=["Accept", "Content-Type"],
)


@app.get("/")
@limiter.limit("10/minute")
async def root(request: Request):
    return {"message": "Welcome to Audio Reconstruction API"}


@app.get("/health-check")
@limiter.limit("10/minute")
async def health_check(request: Request):
    reconstructor = getattr(request.app.state, "reconstructor", None)
    ready = reconstructor is not None and reconstructor.running
    return JSONResponse(
        {"status": "ok" if ready else "degraded", "model_loaded": ready},
        status_code=200 if ready else 503,
    )


@app.post("/model-serve")
@limiter.limit("40/minute")
async def model_serve(request: Request, body: ServeRequest):
    reconstructor: Reconstructor | None = getattr(
        request.app.state, "reconstructor", None
    )
    if reconstructor is None or not reconstructor.running:
        raise HTTPException(503, "Model not loaded.")

    blob_name = body.blobName
    try:
        with tempfile.TemporaryDirectory(prefix="audioreconstruction-") as temp_dir:
            mp3_path = await asyncio.to_thread(uploads.fetch, blob_name, Path(temp_dir))
            try:
                flac_path = Path(temp_dir) / "reconstructed.flac"
                await reconstructor.reconstruct(
                    mp3_path, flac_path, timeout=INFERENCE_TIMEOUT
                )
                download_url, download_name = await asyncio.to_thread(
                    uploads.publish, flac_path, body.filename
                )
                return {
                    "downloadUrl": download_url,
                    "filename": download_name,
                    "size": flac_path.stat().st_size,
                }
            finally:
                await asyncio.to_thread(uploads.discard, blob_name)
    except InvalidUploadName as exc:
        raise HTTPException(400, str(exc)) from exc
    except UploadNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except (UploadTooLarge, AudioRejected) as exc:
        raise HTTPException(413, str(exc)) from exc
    except TimeoutError:
        raise HTTPException(504, "Inference timed out — file may be too big.")
    except StorageUnavailable as exc:
        logger.error("Storage failure: %s", exc)
        raise HTTPException(502, "Storage unavailable.")
    except Exception:
        logger.exception("Inference failed")
        raise HTTPException(500, "Inference failed.")


@app.post("/upload-url")
@limiter.limit("20/minute")
async def upload_url(request: Request):
    """Hand the browser a short-lived, write-only key for one new blob."""
    try:
        url, blob_name = uploads.begin_upload()
    except StorageUnavailable as exc:
        logger.error("Could not mint upload SAS: %s", exc)
        raise HTTPException(503, "Storage unavailable.")

    return {"uploadUrl": url, "blobName": blob_name}
