"""Upload store module: the whole life of an uploaded MP3 and its FLAC result.

Owns blob-name validity, the size limit, cleanup, and download naming. Storage
vendors plug in as a `BlobBackend` adapter (Azure in production, in-memory in
tests). Knows nothing about HTTP.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Protocol

MAX_UPLOAD_BYTES = 25 * 1024 * 1024

# Exactly what the store generates. Nothing else is accepted: the name is
# later used as a temp-file path, so anything looser would be a traversal bug.
_BLOB_NAME_RE = re.compile(r"^[0-9a-f]{32}\.mp3$")
_UNSAFE_STEM_RE = re.compile(r"[^\w\-. ]")


class BlobStorageError(Exception):
    """A backend storage operation did not succeed."""


class UploadError(Exception):
    pass


class InvalidUploadName(UploadError):
    pass


class UploadNotFound(UploadError):
    pass


class UploadTooLarge(UploadError):
    pass


class StorageUnavailable(UploadError):
    pass


class BlobBackend(Protocol):
    def upload_url(self, blob_name: str) -> str: ...
    def download_url(self, blob_name: str, filename: str) -> str: ...
    def size(self, blob_name: str) -> int: ...
    def download(self, blob_name: str, dest: Path) -> None: ...
    def put_output(self, src: Path, blob_name: str) -> None: ...
    def delete(self, blob_name: str) -> None: ...


class UploadStore:
    def __init__(self, backend: BlobBackend, max_bytes: int = MAX_UPLOAD_BYTES) -> None:
        self._backend = backend
        self._max_bytes = max_bytes

    def begin_upload(self) -> tuple[str, str]:
        """Return (upload_url, blob_name) for one new MP3 upload."""
        name = f"{uuid.uuid4().hex}.mp3"
        try:
            return self._backend.upload_url(name), name
        except BlobStorageError as exc:
            raise StorageUnavailable(str(exc)) from exc

    def fetch(self, blob_name: str, dest_dir: Path) -> Path:
        """Validate, size-check and download an upload into `dest_dir`.

        Oversize uploads are deleted here. On success the caller owns cleanup
        via `discard`.
        """
        if not _BLOB_NAME_RE.fullmatch(blob_name):
            raise InvalidUploadName("Invalid blob name.")
        try:
            size = self._backend.size(blob_name)
        except BlobStorageError as exc:
            raise UploadNotFound("Upload not found or expired.") from exc
        if size > self._max_bytes:
            self.discard(blob_name)
            raise UploadTooLarge(
                f"File exceeds {self._max_bytes // (1024 * 1024)} MB limit."
            )
        path = dest_dir / blob_name
        try:
            self._backend.download(blob_name, path)
        except BlobStorageError as exc:
            self.discard(blob_name)
            raise StorageUnavailable(str(exc)) from exc
        return path

    def publish(self, flac_path: Path, filename: str | None) -> tuple[str, str]:
        """Store the result; return (download_url, download_filename)."""
        stem = Path(filename).stem if filename else "output"
        stem = _UNSAFE_STEM_RE.sub("_", stem)[:100] or "output"
        download_name = f"{stem}_reconstructed.flac"
        out_blob = f"{uuid.uuid4().hex}.flac"
        try:
            self._backend.put_output(flac_path, out_blob)
            return self._backend.download_url(out_blob, download_name), download_name
        except BlobStorageError as exc:
            raise StorageUnavailable(str(exc)) from exc

    def discard(self, blob_name: str) -> None:
        """Best-effort delete of an upload. Never raises."""
        self._backend.delete(blob_name)
