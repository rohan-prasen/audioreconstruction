from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
from gcp import app, identity, jobs


def test_listing_filters_expired_and_scopes_query(monkeypatch):
    now = datetime.now(UTC)
    records = [
        {
            "id": "a" * 64,
            "owner": "owner-a",
            "status": "running",
            "files": [],
            "expiresAt": None,
        },
        {
            "id": "b" * 64,
            "owner": "owner-a",
            "status": "completed",
            "files": [],
            "expiresAt": now - timedelta(seconds=1),
        },
        {
            "id": "c" * 64,
            "owner": "owner-b",
            "status": "completed",
            "files": [],
            "expiresAt": now + timedelta(hours=1),
        },
    ]

    class Query:
        def where(self, *, filter):
            self.owner = filter.value
            return self

        def order_by(self, field):
            assert field == "__name__"
            return self

        def limit(self, count):
            assert count in (1, 50)
            self.count = count
            return self

        def stream(self, timeout, read_time=None):
            return [
                SimpleNamespace(
                    id=row["id"], read_time=now, to_dict=lambda row=row: row
                )
                for row in records
                if row["owner"] == self.owner
            ][: self.count]

    monkeypatch.setattr(
        jobs, "database", lambda: SimpleNamespace(collection=lambda _: Query())
    )
    result = jobs.list_jobs("owner-a")
    assert [job["id"] for job in result["jobs"]] == ["a" * 64]
    assert "owner" not in result["jobs"][0]
    assert result["nextCursor"] is None


def test_history_endpoint_uses_authenticated_owner(monkeypatch):
    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(jobs, "atomic", lambda *args: None)
    seen = []
    monkeypatch.setattr(
        jobs,
        "list_jobs",
        lambda owner, cursor: (
            seen.append((owner, cursor)) or {"jobs": [], "nextCursor": None}
        ),
    )
    token = identity.issue_guest("127.0.0.1")
    with TestClient(app.app) as client:
        assert client.get("/api/v1/reconstruction-jobs").status_code == 401
        response = client.get(
            "/api/v1/reconstruction-jobs", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        assert seen[0][0].startswith("guest-")
        assert (
            client.get(
                "/api/v1/reconstruction-jobs?cursor=invalid",
                headers={"Authorization": f"Bearer {token}"},
            ).status_code
            == 400
        )


def test_history_pagination_keeps_cursor_for_filtered_pages(monkeypatch):
    expiry = datetime.now(UTC) - timedelta(hours=1)
    rows = [
        {
            "id": f"{number:064x}",
            "owner": "owner",
            "status": "completed",
            "files": [],
            "expiresAt": expiry,
        }
        for number in range(50)
    ]

    class Query:
        def where(self, *, filter):
            return self

        def order_by(self, field):
            return self

        def start_after(self, cursor):
            assert cursor["__name__"] == "reference"
            return self

        def limit(self, count):
            return self

        def stream(self, timeout, read_time=None):
            return [
                SimpleNamespace(id=row["id"], to_dict=lambda row=row: row)
                for row in rows
            ]

    monkeypatch.setattr(
        jobs, "database", lambda: SimpleNamespace(collection=lambda _: Query())
    )
    monkeypatch.setattr(jobs, "document", lambda *_: "reference")
    stamp = int(datetime.now(UTC).timestamp() * 1_000_000)
    result = jobs.list_jobs("owner", "0" * 64 + f".{stamp}")
    assert result["jobs"] == []
    assert result["nextCursor"] == rows[-1]["id"] + f".{stamp}"


def test_snapshot_pagination_ignores_concurrent_writes(monkeypatch):
    import os
    from uuid import uuid4

    import pytest
    from google.cloud import firestore

    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("requires the Firestore emulator")
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    batch = db.batch()
    for number in range(1, 53):
        job_id = f"{number:064x}"
        batch.set(
            jobs.document("jobs", job_id),
            {
                "id": job_id,
                "owner": "owner",
                "status": "completed",
                "files": [],
                "expiresAt": now + timedelta(seconds=5)
                if number == 52
                else now + timedelta(hours=1),
            },
        )
    batch.commit()
    first = jobs.list_jobs("owner")
    assert len(first["jobs"]) == 50
    assert first["nextCursor"]
    new_id = f"{100:064x}"
    jobs.document("jobs", new_id).set(
        {"id": new_id, "owner": "owner", "status": "queued", "files": []}
    )
    jobs.document("jobs", f"{51:064x}").update({"status": "failed"})

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return now + timedelta(seconds=10)

    monkeypatch.setattr(jobs, "datetime", Later)
    second = jobs.list_jobs("owner", first["nextCursor"])
    assert [job["id"] for job in second["jobs"]] == [f"{51:064x}"]
    assert second["jobs"][0]["status"] == "completed"
    fresh = jobs.list_jobs("owner")
    last = jobs.list_jobs("owner", fresh["nextCursor"])
    assert new_id in [job["id"] for job in last["jobs"]]
    assert last["jobs"][0]["status"] == "failed"
    expired_stamp = int((now - timedelta(hours=2)).timestamp() * 1_000_000)
    with pytest.raises(jobs.JobError) as expired:
        jobs.list_jobs("owner", f"{51:064x}.{expired_stamp}")
    assert expired.value.code == "invalid_cursor"
