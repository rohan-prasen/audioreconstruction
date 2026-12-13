import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from gcp import jobs
from google.cloud import firestore

pytestmark = pytest.mark.skipif(
    not os.getenv("FIRESTORE_EMULATOR_HOST"), reason="requires the Firestore emulator"
)


def test_quota_reads_personal_and_network_from_one_snapshot(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    owner = jobs.document("owners", "test")
    network = jobs.document("networks", "test")
    batch = db.batch()
    batch.set(owner, {"usedMs": 0})
    batch.set(network, {"usedMs": 0})
    batch.commit()

    def update_both():
        for amount in range(1, 16):
            batch = db.batch()
            batch.set(owner, {"usedMs": amount})
            batch.set(network, {"usedMs": amount})
            batch.commit()

    with ThreadPoolExecutor(max_workers=1) as executor:
        writer = executor.submit(update_both)
        for _ in range(16):
            quota = jobs.quota("test", 100, "test", 50)
            assert quota["remainingMs"] - quota["effectiveRemainingMs"] == 50
        writer.result()
    assert owner.get().to_dict() == {"usedMs": 15}
    assert network.get().to_dict() == {"usedMs": 15}


@pytest.mark.parametrize("guest", [True, False])
def test_both_identities_submit_to_shared_dispatch_and_report_quota(monkeypatch, guest):
    from fastapi.testclient import TestClient
    from gcp import app, identity

    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    monkeypatch.setenv("GUEST_SIGNING_KEY", "test-secret")
    owner = identity.Owner(
        key="guest-test" if guest else "clerk-test",
        quota_key="guest-test" if guest else "email-test",
        max_files=5 if guest else 7,
        max_file_ms=300_000 if guest else 420_000,
        quota_ms=600_000 if guest else 6_000_000,
        network_scope="guest" if guest else "clerk",
        network_quota_ms=1_800_000 if guest else 18_000_000,
    )
    monkeypatch.setattr(identity, "resolve", lambda _: owner)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    file_id = "a" * 32
    jobs.document("uploads", file_id).set(
        {"owner": owner.key, "filename": "a.mp3", "cleanupAt": now + timedelta(hours=1)}
    )
    monkeypatch.setattr(
        app.job_audio,
        "inspect",
        lambda *_: {
            "id": file_id,
            "filename": "a.mp3",
            "status": "queued",
            "durationMs": 300_000,
        },
    )
    dispatched = []
    monkeypatch.setattr(app.dispatch, "enqueue", dispatched.append)
    with TestClient(app.app, client=("127.0.0.1", 50000)) as client:
        headers = {"Authorization": "Bearer token", "Idempotency-Key": "key"}
        response = client.post(
            "/api/v1/reconstruction-jobs",
            json={"uploadIds": [file_id]},
            headers=headers,
        )
        assert response.status_code == 202
        quota = client.get("/api/v1/audio-quota", headers=headers).json()
    assert quota["limitMs"] == owner.quota_ms
    assert quota["reservedMs"] == 300_000
    assert dispatched[0]["id"] == response.json()["id"]
    assert dispatched[0]["network"].startswith("guest-" if guest else "clerk-")
    assert len(list(db.collection("networks").stream())) == 1


def test_unavailable_admission_store_does_not_dispatch(monkeypatch):
    from fastapi.testclient import TestClient
    from gcp import app, identity
    from google.api_core.exceptions import ServiceUnavailable

    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    monkeypatch.setenv("GUEST_SIGNING_KEY", "test-secret")
    owner = identity.Owner(
        key="guest-test",
        quota_key="guest-test",
        max_files=5,
        max_file_ms=300_000,
        quota_ms=600_000,
        network_scope="guest",
        network_quota_ms=1_800_000,
    )
    monkeypatch.setattr(identity, "resolve", lambda _: owner)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    file_id = "a" * 32
    jobs.document("uploads", file_id).set(
        {"owner": owner.key, "filename": "a.mp3", "cleanupAt": now + timedelta(hours=1)}
    )
    monkeypatch.setattr(
        app.job_audio,
        "inspect",
        lambda *_: {
            "id": file_id,
            "filename": "a.mp3",
            "status": "queued",
            "durationMs": 300_000,
        },
    )
    atomic = jobs.atomic

    def unavailable(operation, *args, **kwargs):
        if operation is jobs.admit:
            raise ServiceUnavailable("offline")
        return atomic(operation, *args, **kwargs)

    monkeypatch.setattr(jobs, "atomic", unavailable)
    dispatched = []
    monkeypatch.setattr(app.dispatch, "enqueue", dispatched.append)
    with TestClient(app.app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/reconstruction-jobs",
            json={"uploadIds": [file_id]},
            headers={"Authorization": "Bearer token", "Idempotency-Key": "key"},
        )
    assert response.status_code == 503
    assert not dispatched
    assert not list(db.collection("jobs").stream())


def test_guests_share_network_reservations_and_release(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("networks", "network").set(
        {"usedMs": 1_200_000, "reservedMs": 0, "resetAt": now + timedelta(hours=12)}
    )
    for n in range(2):
        jobs.document("uploads", str(n)).set(
            {"owner": f"guest-{n}", "cleanupAt": now + timedelta(hours=1)}
        )

    def submit(n):
        file = {
            "id": str(n),
            "filename": "a.mp3",
            "status": "queued",
            "durationMs": 600_000,
        }
        try:
            return jobs.atomic(
                jobs.admit, f"guest-{n}", 600_000, str(n), str(n), [file], "network"
            )
        except jobs.JobError as error:
            assert error.code == "no_eligible_files"
            return None

    with ThreadPoolExecutor(2) as executor:
        accepted = [job for job in executor.map(submit, range(2)) if job]
    assert len(accepted) == 1
    network = jobs.read(jobs.document("networks", "network"))
    assert network["reservedMs"] == 600_000
    jobs.atomic(jobs.finish, accepted[0]["id"], accepted[0]["owner"])
    assert jobs.read(jobs.document("networks", "network"))["reservedMs"] == 0


def test_network_settlement_is_idempotent(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("uploads", "file").set(
        {"owner": "guest", "cleanupAt": now + timedelta(hours=1)}
    )
    file = {
        "id": "file",
        "filename": "a.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    jobs.atomic(jobs.admit, "guest", 600_000, "job", "fingerprint", [file], "network")
    jobs.atomic(jobs.claim, "job", "claim")
    jobs.atomic(jobs.start_audio, "job", "claim")
    network_ref = jobs.document("networks", "network")
    assert jobs.read(network_ref)["resetAt"] > now + timedelta(hours=23)
    for _ in range(2):
        jobs.atomic(jobs.settle_file, "job", "claim", "file", {"status": "completed"})
    assert jobs.read(network_ref)["usedMs"] == 300_000
    assert jobs.read(network_ref)["reservedMs"] == 0
    jobs.atomic(jobs.finish, "job", None, "claim")


@pytest.mark.parametrize("terminal", ["failure", "expiry", "retry"])
def test_network_reservation_survives_retry_and_releases_terminal_work(
    monkeypatch, terminal
):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("uploads", "file").set(
        {"owner": "guest", "cleanupAt": now + timedelta(hours=1)}
    )
    file = {
        "id": "file",
        "filename": "a.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    jobs.atomic(jobs.admit, "guest", 600_000, "job", "fingerprint", [file], "network")
    network_ref = jobs.document("networks", "network")
    if terminal == "expiry":
        jobs.document("jobs", "job").update(
            {"queueDeadline": now - timedelta(seconds=1)}
        )
        assert jobs.atomic(jobs.expire, "job")
    else:
        jobs.atomic(jobs.claim, "job", "claim")
        jobs.atomic(jobs.start_audio, "job", "claim")
        if terminal == "retry":
            jobs.document("jobs", "job").update(
                {"leaseUntil": now - timedelta(seconds=1)}
            )
            jobs.atomic(jobs.claim, "job", "new-claim")
            assert jobs.read(network_ref)["reservedMs"] == 300_000
            token = "new-claim"
        else:
            token = "claim"
        jobs.atomic(jobs.settle_file, "job", token, "file", {"status": "failed"})
        jobs.atomic(jobs.finish, "job", None, token)
    network = jobs.read(network_ref)
    assert network["reservedMs"] == 0
    assert network["usedMs"] == 0


def test_network_cleanup_keeps_reservations_and_active_window(monkeypatch):
    from gcp import dispatch

    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    ref = jobs.document("networks", "network")
    ref.set({"reservedMs": 1, "cleanupAt": now - timedelta(seconds=1)})
    jobs.atomic(dispatch.clean_network, ref, now)
    assert ref.get().exists
    ref.set({"reservedMs": 0, "cleanupAt": now + timedelta(hours=1)})
    jobs.atomic(dispatch.clean_network, ref, now)
    assert ref.get().exists
    ref.update({"cleanupAt": now - timedelta(seconds=1)})
    jobs.atomic(dispatch.clean_network, ref, now)
    assert not ref.get().exists


def test_finish_succeeds_after_settled_network_cleanup(monkeypatch):
    from gcp import dispatch

    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("uploads", "file").set(
        {"owner": "guest", "cleanupAt": now + timedelta(hours=1)}
    )
    file = {
        "id": "file",
        "filename": "a.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    jobs.atomic(jobs.admit, "guest", 600_000, "job", "fingerprint", [file], "network")
    jobs.atomic(jobs.claim, "job", "claim")
    jobs.atomic(jobs.start_audio, "job", "claim")
    ref = jobs.document("networks", "network")
    ref.update({"resetAt": now - timedelta(seconds=1)})
    jobs.atomic(jobs.settle_file, "job", "claim", "file", {"status": "completed"})
    jobs.atomic(dispatch.clean_network, ref, datetime.now(UTC) + timedelta(seconds=1))
    assert not ref.get().exists
    jobs.atomic(jobs.finish, "job", None, "claim")
    assert jobs.read(jobs.document("control", "admission"))["active"] == 0


def test_old_job_does_not_charge_new_network_window(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("uploads", "file").set(
        {"owner": "guest", "cleanupAt": now + timedelta(hours=1)}
    )
    file = {
        "id": "file",
        "filename": "a.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    jobs.atomic(jobs.admit, "guest", 600_000, "job", "fingerprint", [file], "network")
    jobs.atomic(jobs.claim, "job", "claim")
    jobs.atomic(jobs.start_audio, "job", "claim")
    network_ref = jobs.document("networks", "network")
    network_ref.update({"resetAt": now + timedelta(hours=25), "usedMs": 60_000})
    jobs.atomic(jobs.settle_file, "job", "claim", "file", {"status": "completed"})
    network = jobs.read(network_ref)
    assert network["usedMs"] == 60_000
    assert network["reservedMs"] == 0


def test_concurrent_admission_and_idempotent_settlement(monkeypatch):
    project = "demo-" + uuid4().hex[:16]
    db = firestore.Client(project=project)
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 100,
        }
    )
    owner = "guest-test"
    for number in range(2):
        jobs.document("uploads", str(number)).set(
            {
                "owner": owner,
                "cleanupAt": now + timedelta(hours=1),
            }
        )

    def submit(number):
        name = str(number)
        file = {
            "id": name,
            "filename": "a.mp3",
            "status": "queued",
            "durationMs": 300_000,
        }
        try:
            return jobs.atomic(jobs.admit, owner, 300_000, name, name, [file])
        except jobs.JobError as error:
            assert error.code == "outstanding_job"
            return None

    with ThreadPoolExecutor(2) as executor:
        accepted = [job for job in executor.map(submit, range(2)) if job]
    assert len(accepted) == 1
    job_id = accepted[0]["id"]
    assert submit(int(job_id))["id"] == job_id
    assert jobs.quota(owner, 300_000) == {
        "limitMs": 300_000,
        "usedMs": 0,
        "reservedMs": 300_000,
        "remainingMs": 0,
        "resetAt": None,
        "effectiveRemainingMs": 0,
        "limitedBy": "account",
        "networkResetAt": None,
    }
    assert jobs.atomic(jobs.claim, job_id, "token")["attempt"] == 1
    jobs.atomic(jobs.start_audio, job_id, "token")
    for _ in range(2):
        jobs.atomic(jobs.settle_file, job_id, "token", job_id, {"status": "completed"})
    jobs.atomic(jobs.finish, job_id, None, "token")
    quota = jobs.quota(owner, 300_000)
    assert quota["usedMs"] == 300_000
    assert quota["reservedMs"] == quota["remainingMs"] == 0
    assert quota["resetAt"] > now + timedelta(hours=23)
    control = jobs.read(jobs.document("control", "admission"))
    assert control["active"] == control["queued"] == 0
    assert control["remainingMicrousd"] == 900


def test_reconciliation_releases_expired_running_job_without_a_gpu(monkeypatch):
    project = "demo-" + uuid4().hex[:16]
    db = firestore.Client(project=project)
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "active": 1,
            "queued": 0,
            "queuedMs": 0,
        }
    )
    owner = "guest-waiting"
    job_id = "expired"
    jobs.document("owners", owner).set(
        {
            "outstanding": job_id,
            "reservedMs": 300_000,
            "usedMs": 123,
            "resetAt": now - timedelta(seconds=1),
        }
    )
    jobs.document("jobs", job_id).set(
        {
            "id": job_id,
            "owner": owner,
            "status": "running",
            "leaseUntil": now - timedelta(seconds=1),
            "recoveryDeadline": now,
            "attempt": 1,
            "files": [{"id": "f", "status": "queued", "durationMs": 300_000}],
        }
    )
    assert jobs.quota(owner, 3_000_000)["reservedMs"] == 300_000
    assert jobs.atomic(jobs.expire, job_id)
    assert not jobs.atomic(jobs.expire, job_id)
    assert jobs.quota(owner, 3_000_000)["remainingMs"] == 3_000_000
    assert jobs.read(jobs.document("control", "admission"))["active"] == 0


def test_seventeenth_owner_waits_and_budget_pause_rejects_new_work(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    control = jobs.document("control", "admission")
    control.set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "jobReserveMicrousd": 100,
            "remainingMicrousd": 100,
            "active": 16,
        }
    )
    jobs.document("uploads", "file").set(
        {
            "owner": "guest",
            "cleanupAt": now + timedelta(hours=1),
        }
    )
    file = {
        "id": "file",
        "filename": "valid.mp3",
        "status": "queued",
        "durationMs": 60_000,
    }
    jobs.atomic(jobs.admit, "guest", 3_000_000, "job", "fingerprint", [file])
    with pytest.raises(jobs.JobError, match="worker_capacity"):
        jobs.atomic(jobs.claim, "job", "worker")
    with pytest.raises(jobs.JobError, match="admission_paused"):
        jobs.require_budget(jobs.read(control), now)
    assert jobs.read(control)["active"] == 16
    assert jobs.read(control)["queued"] == 1
    jobs.atomic(jobs.finish, "job", "guest")
    assert jobs.quota("guest", 3_000_000)["remainingMs"] == 3_000_000
    assert jobs.read(control)["queued"] == 0


def test_claim_expired_recovery_releases_slot_once(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set({"active": 1, "queued": 0, "queuedMs": 0})
    jobs.document("owners", "guest").set({"outstanding": "job", "reservedMs": 60000})
    jobs.document("jobs", "job").set(
        {
            "id": "job",
            "owner": "guest",
            "status": "running",
            "attempt": 1,
            "leaseUntil": now - timedelta(seconds=2),
            "recoveryDeadline": now - timedelta(seconds=1),
            "files": [{"id": "file", "status": "queued", "durationMs": 60000}],
        }
    )
    assert jobs.atomic(jobs.claim, "job", "new-claim") is None
    assert jobs.atomic(jobs.claim, "job", "new-claim") is None
    assert jobs.read(jobs.document("control", "admission"))["active"] == 0
    assert jobs.quota("guest", 3000000)["remainingMs"] == 3000000


def test_submission_http_ownership_idempotency_partial_and_dispatch(monkeypatch):
    from fastapi.testclient import TestClient
    from gcp import app, identity
    from google.api_core.exceptions import ServiceUnavailable

    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    monkeypatch.setenv("GUEST_SIGNING_KEY", "test-only-secret")
    token = identity.issue_guest("127.0.0.1")
    owner = identity.resolve("Bearer " + token)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "jobReserveMicrousd": 1,
            "remainingMicrousd": 100,
        }
    )
    ids = ["a" * 32, "b" * 32, "c" * 32]
    for index, file_id in enumerate(ids):
        jobs.document("uploads", file_id).set(
            {
                "owner": owner.key if index < 2 else "someone-else",
                "filename": f"{index}.mp3",
                "cleanupAt": now + timedelta(hours=1),
            }
        )
    jobs.document("owners", owner.key).set({"usedMs": 300000})
    monkeypatch.setattr(
        app.job_audio,
        "inspect",
        lambda file_id, filename, limit: {
            "id": file_id,
            "filename": filename,
            "status": "queued",
            "durationMs": 200000,
        },
    )

    def fail_dispatch(job):
        raise ServiceUnavailable("offline")

    monkeypatch.setattr(app.dispatch, "enqueue", fail_dispatch)
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "test-key"}
    url = "/api/v1/reconstruction-jobs"
    with TestClient(app.app, client=("127.0.0.1", 50000)) as client:
        missing = client.post(
            url,
            json={"uploadIds": [ids[0]]},
            headers={
                "Authorization": headers["Authorization"],
            },
        )
        assert missing.status_code == 422
        assert missing.json()["error"]["code"] == "invalid_request"
        foreign = client.post(url, json={"uploadIds": [ids[2]]}, headers=headers)
        assert foreign.status_code == 404
        assert foreign.json()["error"]["code"] == "upload_not_found"
        accepted = client.post(url, json={"uploadIds": ids[:2]}, headers=headers)
        assert accepted.status_code == 202
        body = accepted.json()
        assert accepted.headers["location"] == f"{url}/{body['id']}"
        assert [file["status"] for file in body["files"]] == ["queued", "rejected"]
        assert body["files"][1]["code"] == "audio_quota_exceeded"
        retry = client.post(url, json={"uploadIds": ids[:2]}, headers=headers)
        assert retry.status_code == 202
        assert retry.json() == body
        conflict = client.post(url, json={"uploadIds": [ids[0]]}, headers=headers)
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "idempotency_conflict"


def test_recreated_clerk_account_shares_quota_not_job_ownership(monkeypatch):
    db = firestore.Client(project="demo-" + uuid4().hex[:16])
    monkeypatch.setattr(jobs, "database", lambda: db)
    now = datetime.now(UTC)
    jobs.document("control", "admission").set(
        {
            "enabled": True,
            "endsAt": now + timedelta(days=1),
            "remainingMicrousd": 1000,
            "jobReserveMicrousd": 1,
        }
    )
    jobs.document("uploads", "file1").set(
        {"owner": "clerk-sub1", "cleanupAt": now + timedelta(hours=1)}
    )
    jobs.document("uploads", "file2").set(
        {"owner": "clerk-sub2", "cleanupAt": now + timedelta(hours=1)}
    )
    file1 = {
        "id": "file1",
        "filename": "a.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    file2 = {
        "id": "file2",
        "filename": "b.mp3",
        "status": "queued",
        "durationMs": 300_000,
    }
    jobs.atomic(
        jobs.admit,
        "clerk-sub1",
        6_000_000,
        "job1",
        "fp1",
        [file1],
        "clerk-net",
        quota_key="email-same",
        network_limit=18_000_000,
    )
    # Recreated account cannot read old account's job
    with pytest.raises(jobs.JobError) as exc:
        jobs.owned_job("clerk-sub2", "job1")
    assert exc.value.status == 404
    # Recreated account is still blocked by outstanding job on shared email quota key
    with pytest.raises(jobs.JobError) as exc:
        jobs.atomic(
            jobs.admit,
            "clerk-sub2",
            6_000_000,
            "job2",
            "fp2",
            [file2],
            "clerk-net",
            quota_key="email-same",
            network_limit=18_000_000,
        )
    assert exc.value.code == "outstanding_job"
    # After job1 completes, recreated account sees the reduced quota
    jobs.atomic(jobs.claim, "job1", "claim1")
    jobs.atomic(jobs.start_audio, "job1", "claim1")
    jobs.atomic(jobs.settle_file, "job1", "claim1", "file1", {"status": "completed"})
    jobs.atomic(jobs.finish, "job1", None, "claim1")
    quota = jobs.quota("email-same", 6_000_000, "clerk-net", 18_000_000)
    assert quota["usedMs"] == 300_000
    assert quota["remainingMs"] == 5_700_000
    assert quota["effectiveRemainingMs"] == 5_700_000
