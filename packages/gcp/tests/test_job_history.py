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
            assert count == 50
            return self

        def stream(self, timeout):
            return [
                SimpleNamespace(id=row["id"], to_dict=lambda row=row: row)
                for row in records
                if row["owner"] == self.owner
            ]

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

        def stream(self, timeout):
            return [
                SimpleNamespace(id=row["id"], to_dict=lambda row=row: row)
                for row in rows
            ]

    monkeypatch.setattr(
        jobs, "database", lambda: SimpleNamespace(collection=lambda _: Query())
    )
    monkeypatch.setattr(jobs, "document", lambda *_: "reference")
    result = jobs.list_jobs("owner", "0" * 64)
    assert result["jobs"] == []
    assert result["nextCursor"] == rows[-1]["id"]
