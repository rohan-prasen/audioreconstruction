from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import re
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from numpy.typing import NDArray
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from .audio_io import copy_metadata, load_audio_sf, write_flac
from .batcher import InferenceBatcher
from .blob_storage import (
    BlobStorageError,
    blob_size,
    delete_blob,
    download_to_path,
    make_download_sas,
    make_upload_sas,
    new_blob_name,
    upload_flac,
)
from .model.config import ModelConfig
from .model.runtime import load_session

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

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "model-assets" / "model.onnx"
INFERENCE_TIMEOUT = 180

# Comma-separated. Defaults to production only; set in dev to add localhost.
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS", "https://audioreconstruction.vercel.app"
    ).split(",")
    if o.strip()
]

# Exactly what new_blob_name() produces. Nothing else is accepted.
_BLOB_NAME_RE = re.compile(r"^[0-9a-f]{32}\.mp3$")
_UNSAFE_STEM_RE = re.compile(r"[^\w\-. ]")


class ServeRequest(BaseModel):
    blobName: str
    filename: str | None = None


def _preprocess_audio(
    input_path: Path,
    cfg: ModelConfig,
) -> list[tuple[NDArray[np.float32], int]]:
    info = sf.info(str(input_path))
    duration = info.frames / info.samplerate
    if duration > 360:
        raise ValueError("Audio exceeds 6 minute limit.")
    if info.frames == 0:
        raise ValueError("Audio contains no samples.")

    waveform = load_audio_sf(
        input_path, target_sr=cfg.sample_rate, channels=cfg.in_channels
    )
    peak = np.abs(waveform).max()
    if peak > 0:
        waveform /= peak

    seg_len = cfg.segment_length
    segments = []
    for start in range(0, waveform.shape[-1], seg_len):
        chunk = waveform[:, start : start + seg_len]
        actual_len = chunk.shape[-1]
        if actual_len < seg_len:
            chunk = np.pad(chunk, ((0, 0), (0, seg_len - actual_len)))
        segments.append((chunk, actual_len))
    return segments


def _encode_flac(
    result: NDArray[np.float32], sample_rate: int, output_path: Path, src_mp3: Path
) -> None:
    write_flac(result, output_path, sample_rate)
    copy_metadata(src_mp3, output_path)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("===== Startup | PID=%d =====", os.getpid())
    app.state.batcher = None
    batcher = None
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
        batcher = InferenceBatcher(session)
        await batcher.warmup(cfg)
        await batcher.start()

        app.state.cfg = cfg
        app.state.batcher = batcher
        logger.info(
            "Model ready in %.1fs | providers=%s",
            time.monotonic() - t0,
            session.get_providers(),
        )
    except Exception:
        logger.exception("Startup failed")
        if batcher is not None:
            await batcher.stop()
            batcher = None

    try:
        yield
    finally:
        app.state.batcher = None
        if batcher is not None:
            await batcher.stop()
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
    batcher = getattr(request.app.state, "batcher", None)
    ready = batcher is not None and batcher.running
    return JSONResponse(
        {"status": "ok" if ready else "degraded", "model_loaded": ready},
        status_code=200 if ready else 503,
    )


@app.post("/model-serve")
@limiter.limit("40/minute")
async def model_serve(request: Request, body: ServeRequest):
    batcher: InferenceBatcher | None = getattr(request.app.state, "batcher", None)
    if batcher is None or not batcher.running:
        raise HTTPException(503, "Model not loaded.")

    blob_name = body.blobName
    if not _BLOB_NAME_RE.fullmatch(blob_name):
        raise HTTPException(400, "Invalid blob name.")

    loop = asyncio.get_running_loop()
    cfg = request.app.state.cfg

    # Size is checked against Azure before any GPU work happens.
    try:
        size = await loop.run_in_executor(None, blob_size, blob_name)
    except BlobStorageError:
        raise HTTPException(404, "Upload not found or expired.")

    if size > MAX_UPLOAD_BYTES:
        await loop.run_in_executor(None, delete_blob, blob_name)
        raise HTTPException(
            413, f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit."
        )

    try:
        with tempfile.TemporaryDirectory(prefix="audioreconstruction-") as temp_dir:
            mp3_path = Path(temp_dir) / blob_name
            await loop.run_in_executor(None, download_to_path, blob_name, mp3_path)

            try:
                segments = await loop.run_in_executor(
                    None, _preprocess_audio, mp3_path, cfg
                )
            except ValueError as exc:
                raise HTTPException(413, str(exc)) from exc

            results = await asyncio.wait_for(
                asyncio.gather(*(batcher.submit(seg) for seg, _ in segments)),
                timeout=INFERENCE_TIMEOUT,
            )

            combined = np.concatenate(
                [
                    result[:, :actual_len]
                    for result, (_, actual_len) in zip(results, segments, strict=True)
                ],
                axis=-1,
            )
            del segments, results

            out_blob = new_blob_name(".flac")
            flac_path = Path(temp_dir) / out_blob
            await loop.run_in_executor(
                None, _encode_flac, combined, cfg.sample_rate, flac_path, mp3_path
            )
            await loop.run_in_executor(None, upload_flac, flac_path, out_blob)

            stem = Path(body.filename).stem if body.filename else "output"
            stem = _UNSAFE_STEM_RE.sub("_", stem)[:100] or "output"
            download_name = f"{stem}_reconstructed.flac"

            return {
                "downloadUrl": make_download_sas(out_blob, download_name),
                "filename": download_name,
                "size": flac_path.stat().st_size,
            }
    except HTTPException:
        raise
    except TimeoutError:
        raise HTTPException(504, "Inference timed out — file may be too big.")
    except BlobStorageError as exc:
        logger.error("Storage failure: %s", exc)
        raise HTTPException(502, "Storage unavailable.")
    except Exception:
        logger.exception("Inference failed")
        raise HTTPException(500, "Inference failed.")
    finally:
        await loop.run_in_executor(None, delete_blob, blob_name)


@app.post("/upload-url")
@limiter.limit("20/minute")
async def upload_url(request: Request):
    """Hand the browser a short-lived, write-only key for one new blob."""
    blob_name = new_blob_name(".mp3")
    try:
        upload_url = make_upload_sas(blob_name)
    except BlobStorageError as exc:
        logger.error("Could not mint upload SAS: %s", exc)
        raise HTTPException(503, "Storage unavailable.")

    return {"uploadUrl": upload_url, "blobName": blob_name}
