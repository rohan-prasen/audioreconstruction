"""Azure Blob Storage: SAS minting and blob transfer.

Knows nothing about HTTP or FastAPI. Callers translate BlobStorageError
into whatever their transport speaks.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from azure.core.exceptions import AzureError
from azure.storage.blob import (
    BlobSasPermissions,
    BlobServiceClient,
    generate_blob_sas,
)


class BlobStorageError(Exception):
    """A backend storage operation did not succeed."""


ACCOUNT = os.getenv("AZURE_STORAGE_ACCOUNT", "")
KEY = os.getenv("AZURE_STORAGE_KEY", "")
UPLOAD_CONTAINER = os.getenv("AZURE_UPLOAD_CONTAINER", "uploads")
OUTPUT_CONTAINER = os.getenv("AZURE_OUTPUT_CONTAINER", "outputs")
ACCOUNT_URL = os.getenv(
    "AZURE_BLOB_ENDPOINT",
    f"https://{ACCOUNT}.blob.core.windows.net",
)

UPLOAD_SAS_MINUTES = 15


_service: BlobServiceClient | None = None


def _require_config() -> None:
    if not ACCOUNT or not KEY:
        raise BlobStorageError(
            "AZURE_STORAGE_ACCOUNT and AZURE_STORAGE_KEY must be set."
        )


def _client() -> BlobServiceClient:
    global _service
    if _service is None:
        _require_config()
        _service = BlobServiceClient(account_url=ACCOUNT_URL, credential=KEY)
    return _service


def _blob(container: str, name: str):
    return _client().get_blob_client(container=container, blob=name)


def _expires_in(**kwargs) -> datetime:
    return datetime.now(UTC) + timedelta(**kwargs)


def _sas(container: str, name: str, permission, expiry, **extra) -> str:
    _require_config()
    token = generate_blob_sas(
        account_name=ACCOUNT,
        container_name=container,
        blob_name=name,
        account_key=KEY,
        permission=permission,
        expiry=expiry,
        **extra,
    )
    return f"{ACCOUNT_URL}/{container}/{name}?{token}"


def make_upload_sas(blob_name: str) -> str:
    """Authorize creation of one blob with Put Blob."""
    return _sas(
        UPLOAD_CONTAINER,
        blob_name,
        BlobSasPermissions(create=True),
        _expires_in(minutes=UPLOAD_SAS_MINUTES),
    )


def upload_flac(src: Path, blob_name: str) -> None:
    try:
        with open(src, "rb") as f:
            _blob(OUTPUT_CONTAINER, blob_name).upload_blob(f, overwrite=True)
    except AzureError as exc:
        raise BlobStorageError(f"Cannot upload {blob_name}: {exc}") from exc
