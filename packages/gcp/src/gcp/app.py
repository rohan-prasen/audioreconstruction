"""CPU-only public job and quota service."""

import ipaddress
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import PureWindowsPath
from typing import Annotated, Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.api_core.exceptions import GoogleAPIError
from google.auth import exceptions as auth_errors
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from pydantic import BaseModel, Field, StringConstraints, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()

from . import blob_storage, dispatch, identity, job_audio, jobs, pages

env = os.getenv("ENVIRONMENT", "dev").strip().lower()
is_prod = env in {"prod", "production"}

app = FastAPI(
    title="Audio Reconstruction",
    version="1.0.0",
    openapi_url=None if is_prod else "/openapi.json",
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    description=(
        "Guests can create a guest session without signing in; signed-in users can use a Clerk token "
        "with a verified email address. Both use the same reconstruction worker. Guests receive 10 audio "
        "minutes per 24 hours; guest jobs from one IP share 30 audio minutes per 24 hours. Accounts receive "
        "100 audio minutes per 24 hours keyed to their canonical verified email (persisting across account "
        "deletion and recreation), and signed-in jobs from one IP share a 300-minute safety cap per 24 hours. "
        "Accepted audio reserves both applicable balances; canceled or failed work releases unused time. "
        "For example, a guest who reserves a four-minute MP3 has six minutes remaining. "
        "If no files fit, the API returns 429; rejected files report audio_quota_exceeded or "
        "network_quota_exceeded. Each window starts when reconstruction first begins."
    ),
)
logger = logging.getLogger(__name__)
NAME = Annotated[str, StringConstraints(min_length=1, max_length=255)]
FILE_ID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
JOB_ID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=["Location", "Retry-After"],
)


@app.exception_handler(jobs.JobError)
async def job_error(request, error):
    headers = {"Cache-Control": "private, no-store"}
    if error.status in (429, 503):
        headers["Retry-After"] = str(error.details.get("retryAfter", 30))
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {"error": {"code": error.code, **error.details}}, error.status, headers
    )


@app.exception_handler(GoogleAPIError)
@app.exception_handler(auth_errors.GoogleAuthError)
@app.exception_handler(blob_storage.BlobStorageError)
async def dependencies_unavailable(request, error):
    logger.warning("Dependency failure: %s", type(error).__name__)
    return await job_error(request, jobs.JobError(503, "service_unavailable"))


@app.exception_handler(RequestValidationError)
async def bad_request(request, error):
    return await job_error(request, jobs.JobError(422, "invalid_request"))


@app.exception_handler(StarletteHTTPException)
async def http_exception(request: Request, exc: StarletteHTTPException):
    if (
        exc.status_code == 404
        and not request.url.path.startswith("/api/")
        and pages.wants_html(request)
    ):
        return pages.restricted_response(request, status_code=404)
    return JSONResponse(
        {"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers
    )


bearer = HTTPBearer(
    auto_error=False,
    description="Enter a guest token from POST /api/v1/guest-sessions or a Clerk session token. Do not include the Bearer prefix.",
)


def owner(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    return identity.resolve(
        f"Bearer {credentials.credentials}" if credentials else None
    )


Owner = Annotated[identity.Owner, Depends(owner)]


class AudioQuota(BaseModel):
    limitMs: int
    usedMs: int
    reservedMs: int
    remainingMs: int
    resetAt: datetime | None
    effectiveRemainingMs: int
    limitedBy: Literal["account", "network"] | None = None
    networkResetAt: datetime | None = None


class UploadRequest(BaseModel):
    filenames: list[NAME] = Field(min_length=1, max_length=7)

    @field_validator("filenames")
    @classmethod
    def validate_filenames(cls, names):
        for name in names:
            if (
                PureWindowsPath(name).name != name
                or not name.lower().endswith(".mp3")
                or len(name) == 4
                or any(ord(char) < 32 for char in name)
            ):
                raise ValueError("Expected MP3 filenames")
        return names


class JobRequest(BaseModel):
    uploadIds: list[FILE_ID] = Field(min_length=1, max_length=7)

    @field_validator("uploadIds")
    @classmethod
    def distinct_ids(cls, ids):
        if len(ids) != len(set(ids)):
            raise ValueError("Expected distinct uploads")
        return ids


def rate(caller, action, count, seconds=60):
    jobs.atomic(
        jobs.rate_limit,
        action + "-" + caller.quota_key,
        count,
        timedelta(seconds=seconds),
    )


def client_ip(request):
    # Cloud Run appends the immediate client address to the forwarded chain.
    trust_cloud_run = bool(os.getenv("K_SERVICE"))
    forwarded = request.headers.get("x-forwarded-for", "")
    candidate = forwarded.rsplit(",", 1)[-1].strip() if trust_cloud_run else ""
    if not candidate and request.client is not None and not trust_cloud_run:
        candidate = request.client.host
    try:
        return ipaddress.ip_address(candidate).compressed
    except ValueError as exc:
        raise jobs.JobError(503, "client_identity_unavailable") from exc


def optional_client_ip(request):
    try:
        return client_ip(request)
    except jobs.JobError:
        return None


@app.get("/", include_in_schema=False)
def root(request: Request):
    return pages.restricted_response(request, status_code=403)


@app.get("/health-check")
def health_check():
    return {"status": "ok"}


@app.post("/api/v1/guest-sessions", status_code=201)
def guest_session(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return {"token": identity.issue_guest(client_ip(request))}


@app.get("/api/v1/audio-quota", response_model=AudioQuota)
def audio_quota(request: Request, caller: Owner, response: Response):
    rate(caller, "status", 60)
    response.headers["Cache-Control"] = "private, no-store"
    address = optional_client_ip(request)
    net_key, net_limit = (
        identity.network_bucket(caller, address) if address else (None, None)
    )
    return jobs.quota(caller.quota_key, caller.quota_ms, net_key, net_limit)


@app.post("/api/v1/uploads", status_code=201)
def uploads(body: UploadRequest, request: Request, caller: Owner, response: Response):
    if len(body.filenames) > caller.max_files:
        raise jobs.JobError(422, "too_many_files")
    jobs.require_budget(
        jobs.read(jobs.document("control", "admission")), datetime.now(UTC)
    )
    rate(caller, "upload", 10)
    net_key, net_limit = identity.network_bucket(caller, client_ip(request))
    jobs.preflight(caller.quota_key, caller.quota_ms, net_key, net_limit)
    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(UTC)
    cleanup = now + timedelta(hours=1)
    sas_expiry = now + timedelta(minutes=blob_storage.UPLOAD_SAS_MINUTES + 1)
    batch = jobs.database().batch()
    results = []
    for filename in body.filenames:
        file_id = uuid4().hex
        results.append(
            {
                "id": file_id,
                "uploadUrl": blob_storage.make_upload_sas(file_id + ".mp3"),
            }
        )
        batch.create(
            jobs.document("uploads", file_id),
            {
                "owner": caller.key,
                "filename": filename,
                "cleanupAt": cleanup,
                "sasExpiresAt": sas_expiry,
            },
        )
    batch.commit(timeout=8)
    return {"uploads": results}


def find_submission(job_id, fingerprint):
    job = jobs.read(jobs.document("jobs", job_id))
    if job and job["fingerprint"] != fingerprint:
        raise jobs.JobError(409, "idempotency_conflict")
    return job


@app.post("/api/v1/reconstruction-jobs", status_code=202)
def submit(
    body: JobRequest,
    request: Request,
    caller: Owner,
    response: Response,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=128)],
):
    if len(body.uploadIds) > caller.max_files:
        raise jobs.JobError(422, "too_many_files")
    job_id = identity.digest(caller.key + ":" + idempotency_key)
    fingerprint = identity.digest(",".join(body.uploadIds))
    job = find_submission(job_id, fingerprint)
    if not job:
        try:
            jobs.require_budget(
                jobs.read(jobs.document("control", "admission")), datetime.now(UTC)
            )
            rate(caller, "submit", 6)
            net_key, net_limit = identity.network_bucket(caller, client_ip(request))
            jobs.preflight(caller.quota_key, caller.quota_ms, net_key, net_limit)
            files = []
            for file_id in body.uploadIds:
                upload = jobs.read(jobs.document("uploads", file_id))
                if upload.get("owner") != caller.key:
                    raise jobs.JobError(404, "upload_not_found")
                if (
                    upload.get("jobId")
                    or upload.get("cleaning")
                    or not upload.get("cleanupAt")
                    or upload["cleanupAt"] <= datetime.now(UTC)
                ):
                    raise jobs.JobError(409, "upload_unavailable")
                files.append(
                    job_audio.inspect(file_id, upload["filename"], caller.max_file_ms)
                )
            job = jobs.atomic(
                jobs.admit,
                caller.key,
                caller.quota_ms,
                job_id,
                fingerprint,
                files,
                net_key,
                quota_key=caller.quota_key,
                network_limit=net_limit,
            )
        except jobs.JobError:
            job = find_submission(job_id, fingerprint)
            if not job:
                raise
    try:
        dispatch.enqueue(job)
    except (GoogleAPIError, auth_errors.GoogleAuthError) as exc:
        logger.warning("Deferred dispatch for %s: %s", job_id, type(exc).__name__)
    response.headers["Location"] = "/api/v1/reconstruction-jobs/" + job_id
    response.headers["Cache-Control"] = "private, no-store"
    return jobs.public_job(job)


@app.get("/api/v1/reconstruction-jobs")
def list_reconstruction_jobs(
    caller: Owner, response: Response, cursor: str | None = None
):
    if cursor and not re.fullmatch(r"[0-9a-f]{64}", cursor):
        raise jobs.JobError(400, "invalid_cursor")
    rate(caller, "status", 60)
    response.headers["Cache-Control"] = "private, no-store"
    return jobs.list_jobs(caller.key, cursor)


@app.get("/api/v1/reconstruction-jobs/{job_id}")
def status(job_id: JOB_ID, caller: Owner, response: Response):
    rate(caller, "status", 60)
    response.headers["Cache-Control"] = "private, no-store"
    return jobs.public_job(jobs.owned_job(caller.key, job_id))


@app.post("/api/v1/reconstruction-jobs/{job_id}/cancel")
def cancel(job_id: JOB_ID, caller: Owner, response: Response):
    rate(caller, "cancel", 10)
    response.headers["Cache-Control"] = "private, no-store"
    jobs.owned_job(caller.key, job_id)
    return jobs.public_job(jobs.atomic(jobs.finish, job_id, caller.key))


@app.get("/api/v1/reconstruction-jobs/{job_id}/files/{file_id}/download")
def download(job_id: JOB_ID, file_id: FILE_ID, caller: Owner, response: Response):
    rate(caller, "download", 30)
    job = jobs.owned_job(caller.key, job_id)
    file = next((item for item in job["files"] if item["id"] == file_id), None)
    if file is None:
        raise jobs.JobError(404, "file_not_found")
    if file["status"] != "completed":
        raise jobs.JobError(409, "file_not_ready")
    expiry = job.get("expiresAt") or datetime.now(UTC) + timedelta(minutes=15)
    response.headers["Cache-Control"] = "private, no-store"
    return job_audio.download_url(file, expiry)


@app.post("/internal/maintenance", include_in_schema=False)
def maintenance(authorization: Annotated[str | None, Header()] = None):
    match = re.fullmatch(r"Bearer (\S+)", authorization or "", re.IGNORECASE)
    if not match:
        raise jobs.JobError(401, "invalid_identity")
    try:
        claims = id_token.verify_oauth2_token(
            match[1], GoogleRequest(), audience=os.environ["MAINTENANCE_AUDIENCE"]
        )
    except (ValueError, auth_errors.GoogleAuthError) as exc:
        raise jobs.JobError(401, "invalid_identity") from exc
    if claims.get("email") != os.environ["MAINTENANCE_INVOKER"] or not claims.get(
        "email_verified"
    ):
        raise jobs.JobError(401, "invalid_identity")
    dispatch.maintain()
    return Response(status_code=204)
