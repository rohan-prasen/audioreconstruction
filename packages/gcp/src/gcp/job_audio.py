"""Inspect and transfer the specific Azure object admitted for reconstruction."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

import soundfile as sf
from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.storage.blob import BlobSasPermissions

from . import blob_storage as blobs
from .jobs import JobError

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def fetch(file_id, path, etag=None):
    blob = blobs._blob(blobs.UPLOAD_CONTAINER, file_id + ".mp3")
    try:
        properties = blob.get_blob_properties()
        if properties.size > MAX_UPLOAD_BYTES:
            raise JobError(422, "file_too_large")
        if etag and properties.etag != etag:
            raise JobError(422, "upload_changed")
        with path.open("wb") as output:
            blob.download_blob(
                etag=properties.etag, match_condition=MatchConditions.IfNotModified
            ).readinto(output)
    except ResourceNotFoundError as exc:
        raise JobError(422, "upload_missing") from exc
    except AzureError as exc:
        if getattr(exc, "status_code", None) == 412:
            raise JobError(422, "upload_changed") from exc
        raise JobError(503, "storage_unavailable") from exc
    return properties.etag


def inspect(file_id, filename, max_ms):
    file = {"id": file_id, "filename": filename}
    try:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.mp3"
            etag = fetch(file_id, path)
            with sf.SoundFile(path) as audio:
                if audio.format != "MP3" or audio.subtype != "MPEG_LAYER_III":
                    raise JobError(422, "mp3_required")
                maximum_frames = max_ms * audio.samplerate // 1000
                if audio.frames > maximum_frames:
                    raise JobError(422, "audio_too_long")
                frames = 0
                for block in audio.blocks(blocksize=65536, dtype="float32"):
                    frames += len(block)
                    if frames > maximum_frames:
                        raise JobError(422, "audio_too_long")
                if not frames:
                    raise JobError(422, "invalid_mp3")
                duration = (frames * 1000 + audio.samplerate - 1) // audio.samplerate
        return {**file, "etag": etag, "status": "queued", "durationMs": duration}
    except sf.SoundFileError:
        return {**file, "status": "rejected", "code": "invalid_mp3"}
    except JobError as exc:
        if exc.status >= 500:
            raise
        return {**file, "status": "rejected", "code": exc.code}


def output_name(job_id, file_id, token):
    return f"{job_id}-{file_id}-{token}.flac"


def download_url(file, expiry):
    name = Path(file["filename"]).stem + "_reconstructed.flac"
    expires = min(expiry, datetime.now(UTC) + timedelta(minutes=15))
    url = blobs._sas(
        blobs.OUTPUT_CONTAINER,
        file["output"],
        BlobSasPermissions(read=True),
        expires,
        content_type="audio/flac",
        content_disposition="attachment; filename*=UTF-8''" + quote(name, safe=""),
    )
    return {"downloadUrl": url, "filename": name, "expiresAt": expires}


def delete(container, name):
    try:
        blobs._blob(container, name).delete_blob(delete_snapshots="include")
    except ResourceNotFoundError:
        pass
