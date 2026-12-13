from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from gcp import dispatch, jobs


def test_failure_is_reported_after_other_categories_continue(monkeypatch):
    snapshots = {
        "uploads": [SimpleNamespace(id="broken"), SimpleNamespace(id="healthy")],
        "networks": [],
        "dispatch": [],
        "cleanup": [],
        "expired": [],
    }
    visited = []

    def document(_collection, kind):
        return SimpleNamespace(kind=kind)

    def due(collection, field, now, cursor):
        kind = {
            ("uploads", "cleanupAt"): "uploads",
            ("networks", "cleanupAt"): "networks",
            ("jobs", "dispatchAt"): "dispatch",
            ("jobs", "cleanupAt"): "cleanup",
            ("jobs", "expiresAt"): "expired",
        }[collection, field]
        visited.append(kind)
        return snapshots[kind]

    def remove(file_id):
        if file_id == "broken":
            raise OSError("storage unavailable")
        visited.append(file_id)

    monkeypatch.setattr(jobs, "document", document)
    monkeypatch.setattr(jobs, "read", lambda ref: {})
    monkeypatch.setattr(dispatch, "due", due)
    monkeypatch.setattr(dispatch, "remove_upload", remove)
    with pytest.raises(jobs.JobError) as failure:
        dispatch.maintain()
    assert failure.value.status == 503
    assert failure.value.code == "maintenance_incomplete"
    assert "healthy" in visited
    assert "cleanup" in visited and "expired" in visited


def test_maintenance_endpoint_reports_partial_failure(monkeypatch):
    from fastapi.testclient import TestClient
    from gcp import app

    monkeypatch.setenv("MAINTENANCE_AUDIENCE", "test-audience")
    monkeypatch.setenv("MAINTENANCE_INVOKER", "scheduler@example.com")
    monkeypatch.setattr(
        app.id_token,
        "verify_oauth2_token",
        lambda *args, **kwargs: {
            "email": "scheduler@example.com",
            "email_verified": True,
        },
    )

    def failed():
        raise jobs.JobError(503, "maintenance_incomplete")

    monkeypatch.setattr(dispatch, "maintain", failed)
    with TestClient(app.app) as client:
        response = client.post(
            "/internal/maintenance", headers={"Authorization": "Bearer test"}
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "maintenance_incomplete"
    assert "retry-after" in response.headers


def test_failed_job_cleanup_keeps_marker_and_completed_output(monkeypatch):
    now = datetime.now(UTC)
    job = {
        "id": "job",
        "files": [{"id": "file", "output": "job-file-token.flac"}],
        "claims": ["token"],
        "cleanupAt": now,
    }
    ref = SimpleNamespace(update=lambda *_: pytest.fail("must preserve cleanup marker"))
    snapshot = SimpleNamespace(id="job", reference=ref, to_dict=lambda: job)
    monkeypatch.setattr(jobs, "document", lambda *_: object())
    monkeypatch.setattr(jobs, "read", lambda *_: {})
    monkeypatch.setattr(
        dispatch,
        "due",
        lambda collection, field, *_: (
            [snapshot] if (collection, field) == ("jobs", "cleanupAt") else []
        ),
    )
    monkeypatch.setattr(
        dispatch,
        "remove_upload",
        lambda *_: (_ for _ in ()).throw(OSError("unavailable")),
    )
    deleted = []
    monkeypatch.setattr(
        dispatch.job_audio, "delete", lambda *args: deleted.append(args)
    )
    with pytest.raises(jobs.JobError):
        dispatch.maintain()
    assert deleted == []


def test_cleanup_keeps_published_output_until_expiry(monkeypatch):
    job = {
        "id": "job",
        "files": [{"id": "file", "output": "job-file-current.flac"}],
        "claims": ["old", "current"],
    }
    deleted = []
    monkeypatch.setattr(
        dispatch.job_audio, "delete", lambda _container, name: deleted.append(name)
    )
    dispatch.remove_outputs(job, keep_completed=True)
    assert deleted == ["job-file-old.flac"]
    dispatch.remove_outputs(job, keep_completed=False)
    assert deleted[-2:] == ["job-file-old.flac", "job-file-current.flac"]


def test_scan_wraps_past_64_failed_items_and_retries(monkeypatch):
    import os
    from uuid import uuid4

    from google.cloud import firestore

    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("requires the Firestore emulator")
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC) - timedelta(minutes=1)
    batch = db.batch()
    for i in range(65):
        batch.set(jobs.document("uploads", f"{i:032x}"), {"cleanupAt": now})
    batch.commit()
    successful = []

    def remove(file_id):
        if int(file_id, 16) < 64:
            raise OSError("unavailable")
        successful.append(file_id)

    monkeypatch.setattr(dispatch, "remove_upload", remove)
    with pytest.raises(jobs.JobError):
        dispatch.maintain()
    dispatch.maintain()
    assert successful == [f"{64:032x}"]
    with pytest.raises(jobs.JobError):
        dispatch.maintain()


def test_stale_run_cannot_overwrite_newer_cursor(monkeypatch):
    import os
    from uuid import uuid4

    from google.cloud import firestore

    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("requires the Firestore emulator")
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    ref = jobs.document("maintenance_cursors", "uploads")
    old = {"id": "old", "dueAt": datetime.now(UTC) - timedelta(seconds=10)}
    new = {"id": "new", "dueAt": datetime.now(UTC)}
    ref.set(new)
    jobs.atomic(dispatch.advance_cursor, ref, old, None)
    assert jobs.read(ref) == new
    jobs.atomic(dispatch.advance_cursor, ref, new, None)
    assert not jobs.read(ref)
