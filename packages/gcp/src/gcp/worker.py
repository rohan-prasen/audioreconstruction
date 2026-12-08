"""Private Cloud Run worker. IAM authorizes Cloud Tasks invocations."""

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from google.api_core.exceptions import GoogleAPIError
from pydantic import BaseModel, Field

load_dotenv()

from . import blob_storage, dispatch, job_audio, jobs
from .model.config import ModelConfig
from .model.runtime import load_session
from .reconstruction import AudioRejected, Reconstructor

logger = logging.getLogger(__name__)
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[2] / "model-assets" / "model.onnx"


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


app = FastAPI(title="Audio Reconstruction Worker", lifespan=lifespan)


class Task(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{64}$")


@app.get("/health-check")
async def health(request: Request):
    model = request.app.state.reconstructor
    if not model or not model.running:
        raise HTTPException(503, "Model unavailable")
    return {"status": "ok"}


async def reconstruct_file(model, job, file, token, timeout):
    output = job_audio.output_name(job["id"], file["id"], token)
    with TemporaryDirectory() as directory:
        source = Path(directory) / "audio.mp3"
        result = Path(directory) / "audio.flac"
        try:
            await asyncio.to_thread(job_audio.fetch, file["id"], source, file["etag"])
            await asyncio.to_thread(jobs.atomic, jobs.start_audio, job["id"], token)
            await model.reconstruct(source, result, timeout=timeout, max_duration_s=420)
        except jobs.JobError as error:
            if error.status >= 500:
                raise
            return {"status": "failed", "code": error.code}
        except AudioRejected:
            return {"status": "failed", "code": "invalid_mp3"}
        await asyncio.to_thread(blob_storage.upload_flac, result, output)
        return {"status": "completed", "output": output, "size": result.stat().st_size}


@app.post("/internal/reconstruct", status_code=204)
async def reconstruct(task: Task, request: Request):
    await health(request)
    token = uuid4().hex
    try:
        job = await asyncio.to_thread(jobs.atomic, jobs.claim, task.id, token)
        if not job:
            return Response(status_code=204)
        model = request.app.state.reconstructor
        timeout = min(jobs.LEASE.total_seconds(), dispatch.DELIVERY_DEADLINE) - 60
        async with asyncio.timeout(timeout):
            for file in job["files"]:
                if file["status"] != "queued":
                    continue
                result = await reconstruct_file(model, job, file, token, timeout)
                try:
                    await asyncio.to_thread(
                        jobs.atomic,
                        jobs.settle_file,
                        task.id,
                        token,
                        file["id"],
                        result,
                    )
                except jobs.JobError as exc:
                    if exc.code == "claim_lost" and result.get("output"):
                        await asyncio.to_thread(
                            job_audio.delete,
                            blob_storage.OUTPUT_CONTAINER,
                            result["output"],
                        )
                    raise
            await asyncio.to_thread(jobs.atomic, jobs.finish, task.id, None, token)
    except (jobs.JobError, GoogleAPIError, TimeoutError) as exc:
        logger.warning("Delivery of %s delayed: %s", task.id, type(exc).__name__)
        raise HTTPException(503, "Retry reconstruction") from exc
    return Response(status_code=204)
