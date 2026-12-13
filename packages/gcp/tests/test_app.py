import base64
import json

import numpy as np
import onnx
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from gcp import app as api_app
from gcp import jobs, worker
from mutagen.flac import FLAC
from mutagen.id3 import APIC, COMM, ID3, TIT2
from onnx import TensorProto, helper

COVER = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jQioAAAAASUVORK5CYII="
)


@pytest.fixture
def model_path(tmp_path, monkeypatch):
    path = tmp_path / "model.onnx"
    shape = ["batch", 2, 1024]
    graph = helper.make_graph(
        [helper.make_node("Identity", ["audio"], ["audio_out"])],
        "test",
        [helper.make_tensor_value_info("audio", TensorProto.FLOAT, shape)],
        [helper.make_tensor_value_info("audio_out", TensorProto.FLOAT, shape)],
    )
    onnx.save(
        helper.make_model(
            graph, opset_imports=[helper.make_opsetid("", 18)], ir_version=9
        ),
        path,
    )
    path.with_name("config.json").write_text(
        json.dumps({"sample_rate": 44100, "segment_length": 1024, "in_channels": 2})
    )
    monkeypatch.setenv("MODEL_PATH", str(path))
    monkeypatch.delenv("CONFIG_PATH", raising=False)
    monkeypatch.delenv("REQUIRE_CUDA", raising=False)
    return path


@pytest.fixture
def stored_mp3(tmp_path):
    src = tmp_path / "source.mp3"
    audio = np.sin(np.arange(2400, dtype=np.float32) * 0.15) * 0.5
    sf.write(src, audio, 24000, format="MP3")
    tags = ID3()
    tags.add(TIT2(encoding=3, text=["Test title"]))
    tags.add(COMM(encoding=3, lang="eng", desc="comment", text=["Test comment"]))
    tags.add(APIC(encoding=3, mime="image/png", type=3, data=COVER))
    tags.save(src)
    return src


def test_worker_warmup_reconstruction_and_metadata(
    model_path, stored_mp3, tmp_path, monkeypatch
):
    import shutil

    output = tmp_path / "output.flac"
    file = {"id": "a" * 32, "etag": '"tag"', "status": "queued"}
    job_id = "b" * 64
    settled = []

    def atomic(operation, *args):
        if operation is jobs.claim:
            return {"id": job_id, "files": [file]}
        if operation is jobs.settle_file:
            settled.append(args[-1])

    monkeypatch.setattr(jobs, "atomic", atomic)
    monkeypatch.setattr(
        worker.job_audio,
        "fetch",
        lambda _id, dest, _tag: shutil.copyfile(stored_mp3, dest),
    )
    monkeypatch.setattr(
        worker.blob_storage,
        "upload_flac",
        lambda path, _name: shutil.copyfile(path, output),
    )

    with TestClient(worker.app) as client:
        assert client.get("/health-check").status_code == 200
        assert (
            client.post("/internal/reconstruct", json={"id": job_id}).status_code == 204
        )

    assert settled[0]["status"] == "completed"
    assert settled[0]["size"] == output.stat().st_size
    flac = FLAC(output)
    assert flac["title"] == ["Test title"]
    assert flac["comment"] == ["Test comment"]
    assert flac.pictures[0].data == COVER
    audio, rate = sf.read(output)
    assert rate == 44100
    expected = (sf.info(stored_mp3).frames * 44100 + 24000 - 1) // 24000
    assert audio.shape == (expected, 2)
    np.testing.assert_array_equal(audio[:, 0], audio[:, 1])


def test_worker_health_is_unavailable_when_startup_fails(model_path):
    model_path.unlink()
    with TestClient(worker.app) as client:
        assert client.get("/health-check").status_code == 503
        assert (
            client.post("/internal/reconstruct", json={"id": "a" * 64}).status_code
            == 503
        )


def test_public_quota_requires_identity_and_does_not_load_model(monkeypatch):
    from gcp import identity

    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(jobs, "atomic", lambda *args: None)
    monkeypatch.setattr(
        jobs,
        "quota",
        lambda owner, limit, network=None, network_limit=None: {
            "limitMs": limit,
            "usedMs": 0,
            "reservedMs": 300000,
            "remainingMs": limit - 300000,
            "resetAt": None,
            "effectiveRemainingMs": limit - 300000,
            "limitedBy": None,
            "networkResetAt": None,
        },
    )
    token = identity.issue_guest("127.0.0.1")
    with TestClient(api_app.app, client=("127.0.0.1", 50000)) as client:
        schema = client.get("/openapi.json").json()
        assert "10 audio minutes" in schema["info"]["description"]
        assert "30 audio minutes" in schema["info"]["description"]
        assert "300-minute safety cap" in schema["info"]["description"]
        assert "network_quota_exceeded" in schema["info"]["description"]
        assert (
            schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
        )
        for path, methods in schema["paths"].items():
            for operation in methods.values():
                if path not in ("/health-check", "/api/v1/guest-sessions"):
                    assert operation["security"] == [{"HTTPBearer": []}]
                else:
                    assert "security" not in operation
        assert client.get("/health-check").status_code == 200
        assert client.get("/api/v1/audio-quota").status_code == 401
        assert (
            client.get(
                "/api/v1/audio-quota", headers={"Authorization": f"Bearer {token}bad"}
            ).status_code
            == 401
        )
        response = client.get(
            "/api/v1/audio-quota", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.headers["cache-control"] == "private, no-store"
        assert response.json() == {
            "limitMs": 600000,
            "usedMs": 0,
            "reservedMs": 300000,
            "remainingMs": 300000,
            "resetAt": None,
            "effectiveRemainingMs": 300000,
            "limitedBy": None,
            "networkResetAt": None,
        }


def test_account_identity_keeps_account_limits_and_persists_quota_key(monkeypatch):
    from types import SimpleNamespace

    from gcp import identity

    monkeypatch.setenv("CLERK_ISSUER", "https://clerk.example")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.delenv("IDENTITY_HASH_KEY", raising=False)
    monkeypatch.delenv("ACCOUNT_NETWORK_QUOTA_MS", raising=False)
    monkeypatch.setattr(
        identity,
        "clerk_keys",
        lambda issuer: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key="key")
        ),
    )
    claims_by_token = {
        "account-1": {
            "azp": "https://example.com",
            "sub": "user_first",
            "sid": "session_1",
            "email": "Alice.Example+alias@googlemail.com",
            "email_verified": True,
        },
        "account-2": {
            "azp": "https://example.com",
            "sub": "user_recreated",
            "sid": "session_2",
            "email": "aliceexample@gmail.com",
            "email_verified": True,
        },
    }
    monkeypatch.setattr(
        identity.jwt,
        "decode",
        lambda token, *args, **kwargs: claims_by_token[token],
    )
    first = identity.resolve("Bearer account-1")
    recreated = identity.resolve("Bearer account-2")
    assert (first.quota_ms, first.max_files, first.max_file_ms) == (
        6_000_000,
        7,
        420_000,
    )
    assert first.network_scope == "clerk"
    assert first.network_quota_ms == 18_000_000
    assert first.key != recreated.key
    assert first.quota_key == recreated.quota_key
    assert first.quota_key.startswith("email-")


def test_canonical_email_normalizes_gmail_and_preserves_custom_domains():
    from gcp import identity

    assert (
        identity.canonical_email(" A.B+tag@GoogleMail.com ")
        == identity.canonical_email("ab@gmail.com")
        == "ab@gmail.com"
    )
    assert identity.canonical_email("User+1@outlook.com") == "user@outlook.com"
    assert identity.canonical_email(
        "first.last@company.com"
    ) != identity.canonical_email("firstlast@company.com")
    for bad in ("", "not-an-email", "a@b", "@gmail.com", ".+tag@gmail.com", None):
        with pytest.raises((TypeError, ValueError)):
            identity.canonical_email(bad)


@pytest.mark.parametrize(
    "extra_claims",
    [
        {"email": "user@gmail.com", "email_verified": False},
        {"email": "user@gmail.com", "email_verified": "true"},
        {"email": "user@gmail.com"},
        {"email_verified": True},
    ],
)
def test_unverified_clerk_email_returns_403(monkeypatch, extra_claims):
    from types import SimpleNamespace

    from gcp import identity

    monkeypatch.setenv("CLERK_ISSUER", "https://clerk.example")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(
        identity,
        "clerk_keys",
        lambda issuer: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key="key")
        ),
    )
    monkeypatch.setattr(
        identity.jwt,
        "decode",
        lambda *args, **kwargs: {
            "azp": "https://example.com",
            "sub": "user_unverified",
            "sid": "session",
            **extra_claims,
        },
    )
    with TestClient(api_app.app, client=("127.0.0.1", 50000)) as client:
        response = client.get(
            "/api/v1/audio-quota", headers={"Authorization": "Bearer clerk-token"}
        )
    assert response.status_code == 403
    assert "www-authenticate" not in response.headers
    assert response.json()["error"]["code"] == "email_unverified"


def test_uploads_preflight_blocks_before_minting_sas(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from gcp import identity

    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(jobs, "atomic", lambda *args, **kwargs: None)
    monkeypatch.setattr(jobs, "document", lambda col, key: (col, key))
    now = datetime.now(UTC)
    reset_at = now + timedelta(hours=5)
    monkeypatch.setattr(
        jobs,
        "read",
        lambda ref: {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        },
    )
    sas_called = []
    monkeypatch.setattr(
        api_app.blob_storage, "make_upload_sas", lambda name: sas_called.append(name)
    )
    monkeypatch.setattr(
        jobs,
        "preflight",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            jobs.JobError(429, "audio_quota_exceeded", resetAt=reset_at.isoformat())
        ),
    )
    token = identity.issue_guest("127.0.0.1")
    with TestClient(api_app.app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/uploads",
            json={"filenames": ["song.mp3"]},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "audio_quota_exceeded"
    assert response.json()["error"]["resetAt"] == reset_at.isoformat()
    assert not sas_called


def test_audio_quota_reports_network_limit_when_tighter(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from gcp import identity

    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(jobs, "atomic", lambda *args, **kwargs: None)
    monkeypatch.setattr(jobs.firestore, "transactional", lambda operation: operation)
    monkeypatch.setattr(
        jobs,
        "database",
        lambda: type("DB", (), {"transaction": lambda self, **kwargs: None})(),
    )
    now = datetime.now(UTC)
    net_reset = now + timedelta(hours=3)
    owner_doc = {"usedMs": 0, "reservedMs": 0, "resetAt": None}
    net_doc = {"usedMs": 1_680_000, "reservedMs": 0, "resetAt": net_reset}

    class FakeRef:
        def __init__(self, col, key):
            self.col = col
            self.key = key

    monkeypatch.setattr(jobs, "document", lambda col, key: FakeRef(col, key))
    monkeypatch.setattr(
        jobs,
        "read",
        lambda ref, transaction=None: owner_doc if ref.col == "owners" else net_doc,
    )
    token = identity.issue_guest("127.0.0.1")
    with TestClient(api_app.app, client=("127.0.0.1", 50000)) as client:
        response = client.get(
            "/api/v1/audio-quota", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["remainingMs"] == 600_000
    assert body["effectiveRemainingMs"] == 120_000
    assert body["limitedBy"] == "network"
    assert body["networkResetAt"] is not None


def test_audio_quota_fails_closed_without_client_ip(monkeypatch):
    from gcp import identity

    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setattr(jobs, "atomic", lambda *args: None)
    monkeypatch.setattr(
        jobs,
        "quota",
        lambda *args: {
            "limitMs": 1,
            "usedMs": 0,
            "reservedMs": 0,
            "remainingMs": 1,
            "effectiveRemainingMs": 1,
            "resetAt": None,
        },
    )
    token = identity.issue_guest("127.0.0.1")
    with TestClient(api_app.app, client=("unknown", 50000)) as client:
        response = client.get(
            "/api/v1/audio-quota", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "client_identity_unavailable"
    assert "retry-after" in response.headers


def test_audio_quota_fails_closed_when_snapshot_unavailable(monkeypatch):
    from gcp import identity
    from google.api_core.exceptions import ServiceUnavailable

    monkeypatch.setenv("GUEST_SIGNING_KEY", "local-only")
    monkeypatch.setattr(jobs, "atomic", lambda *args: None)

    def unavailable(*args):
        raise ServiceUnavailable("unavailable")

    monkeypatch.setattr(jobs, "quota", unavailable)
    token = identity.issue_guest("127.0.0.1")
    with TestClient(api_app.app, client=("127.0.0.1", 50000)) as client:
        response = client.get(
            "/api/v1/audio-quota", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "retry-after" in response.headers


def test_guest_session_fails_closed_without_client_ip(monkeypatch):
    monkeypatch.delenv("K_SERVICE", raising=False)
    with TestClient(api_app.app, client=("unknown", 50000)) as client:
        response = client.post("/api/v1/guest-sessions")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "client_identity_unavailable"


def test_audio_validation_checks_codec_and_decodable_duration(
    tmp_path, stored_mp3, monkeypatch
):
    import shutil

    from gcp import job_audio

    monkeypatch.setattr(
        job_audio,
        "fetch",
        lambda _id, dest: shutil.copyfile(stored_mp3, dest) and '"tag"',
    )
    exact = job_audio.inspect("a" * 32, "song.mp3", 100)
    assert exact["durationMs"] == 100
    assert job_audio.inspect("a" * 32, "song.mp3", 99)["code"] == "audio_too_long"

    wav = tmp_path / "not-an-mp3"
    sf.write(wav, np.zeros(400, dtype=np.float32), 8000, format="WAV")
    monkeypatch.setattr(
        job_audio, "fetch", lambda _id, dest: shutil.copyfile(wav, dest) and '"tag"'
    )
    assert job_audio.inspect("a" * 32, "song.mp3", 100)["code"] == "mp3_required"


def test_azure_transport_failure_is_retryable(monkeypatch, tmp_path):
    from azure.core.exceptions import ServiceRequestError
    from gcp import job_audio

    class DisconnectedBlob:
        def get_blob_properties(self):
            raise ServiceRequestError("Azure is unreachable")

    monkeypatch.setattr(job_audio.blobs, "_blob", lambda *args: DisconnectedBlob())
    with pytest.raises(jobs.JobError) as exc:
        job_audio.fetch("a" * 32, tmp_path / "audio.mp3")
    assert exc.value.status == 503


def test_dispatch_uses_stable_name_and_worker_audience(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from gcp import dispatch
    from google.cloud import tasks_v2

    worker_url = "https://worker.example.test"
    called = []
    monkeypatch.setenv("WORKER_URL", worker_url)
    monkeypatch.setenv("TASK_QUEUE", "projects/p/locations/a/queues/reconstruction")
    monkeypatch.setenv("TASK_INVOKER", "tasks@example.test")

    class TaskClient:
        def create_task(self, parent, task, timeout):
            called.append(tasks_v2.Task(task))

    monkeypatch.setattr(dispatch, "task_client", TaskClient)
    now = datetime.now(UTC)
    job = {"id": "a" * 64, "status": "queued", "attempt": 0, "dispatchAt": now}
    dispatch.enqueue(job)
    dispatch.enqueue({**job, "dispatchAt": now + timedelta(minutes=2)})
    assert called[0].name == called[1].name
    assert called[0].http_request.url == worker_url + "/internal/reconstruct"
    assert called[0].http_request.oidc_token.audience == worker_url


def test_root_and_unknown_browser_routes_return_branded_html(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS", "https://app.audioreconstruction.dev,http://localhost:5173"
    )
    with TestClient(api_app.app) as client:
        html_root = client.get("/", headers={"Accept": "text/html"})
        assert html_root.status_code == 403
        assert html_root.headers["content-type"].startswith("text/html")
        assert html_root.headers["cache-control"] == "private, no-store"
        assert "You aren't allowed here." in html_root.text
        assert "audioreconstruction" in html_root.text
        assert 'href="https://app.audioreconstruction.dev"' in html_root.text
        assert "#07080a" in html_root.text

        json_root = client.get("/", headers={"Accept": "application/json"})
        assert json_root.status_code == 403
        assert json_root.json()["error"]["code"] == "forbidden"

        html_404 = client.get("/not-a-route", headers={"Accept": "text/html"})
        assert html_404.status_code == 404
        assert html_404.headers["content-type"].startswith("text/html")
        assert "404 · NOT FOUND" in html_404.text

        api_404 = client.get("/api/v1/does-not-exist", headers={"Accept": "text/html"})
        assert api_404.status_code == 404
        assert api_404.headers["content-type"].startswith("application/json")
        assert api_404.json() == {"detail": "Not Found"}
