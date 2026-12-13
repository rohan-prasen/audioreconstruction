"""Firestore transactions for admission, execution and allowance accounting."""

import os
import random
import re
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from google.api_core.exceptions import Aborted
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

WINDOW = timedelta(hours=24)
ACTIVE_LIMIT = 16
QUEUE_LIMIT = 32
QUEUE_AUDIO_MS = 960 * 60_000
DEFAULT_NETWORK_QUOTA_MS = 1_800_000
QUEUE_AGE = timedelta(seconds=int(os.getenv("QUEUE_MAX_WAIT_SECONDS", "1800")))
LEASE = timedelta(seconds=int(os.getenv("WORKER_LEASE_SECONDS", "840")))
MAX_ATTEMPTS = 2


class JobError(Exception):
    def __init__(self, status, code, **details):
        self.status = status
        self.code = code
        self.details = details


@lru_cache
def database():
    return firestore.Client(database=os.getenv("FIRESTORE_DATABASE", "(default)"))


def document(collection, key):
    return database().collection(collection).document(key)


def read(ref, transaction=None):
    return ref.get(transaction=transaction, timeout=8).to_dict() or {}


def quota_account(job, transaction):
    ref = document("owners", job.get("quotaKey", job["owner"]))
    return ref, read(ref, transaction)


def network_account(job, transaction):
    ref = document("networks", job["network"]) if job.get("network") else None
    return (ref, read(ref, transaction)) if ref else (None, None)


def atomic(operation, *args, **kwargs):
    for attempt in range(3):
        try:
            return firestore.transactional(operation)(
                database().transaction(max_attempts=2), *args, **kwargs
            )
        except (Aborted, ValueError) as error:
            if isinstance(error, ValueError) and not isinstance(
                error.__cause__, Aborted
            ):
                raise
            if attempt == 2:
                raise JobError(503, "transaction_contended") from error
            time.sleep(random.uniform(0.025, 0.125) * (attempt + 1))


def quota_state(owner_data, now):
    reset = owner_data.get("resetAt")
    if reset is not None and reset <= now:
        return {
            "usedMs": 0,
            "reservedMs": owner_data.get("reservedMs", 0),
            "resetAt": None,
        }
    return {
        "usedMs": owner_data.get("usedMs", 0),
        "reservedMs": owner_data.get("reservedMs", 0),
        "resetAt": reset,
    }


def quota(owner, limit, network=None, network_limit=None):
    return firestore.transactional(_quota_snapshot)(
        database().transaction(read_only=True), owner, limit, network, network_limit
    )


def _quota_snapshot(transaction, owner, limit, network, network_limit):
    now = datetime.now(UTC)
    state = quota_state(read(document("owners", owner), transaction), now)
    owner_remaining = max(0, limit - state["usedMs"] - state["reservedMs"])
    effective_remaining = owner_remaining
    limited_by = "account" if owner_remaining == 0 else None
    network_reset_at = None
    if network and network_limit is not None:
        net_state = quota_state(read(document("networks", network), transaction), now)
        net_remaining = max(
            0, network_limit - net_state["usedMs"] - net_state["reservedMs"]
        )
        if net_remaining < effective_remaining:
            effective_remaining = net_remaining
            limited_by = "network"
            network_reset_at = net_state["resetAt"]
    return {
        **state,
        "limitMs": limit,
        "remainingMs": owner_remaining,
        "effectiveRemainingMs": effective_remaining,
        "limitedBy": limited_by,
        "networkResetAt": network_reset_at,
    }


def preflight(quota_key, limit, network=None, network_limit=None):
    now = datetime.now(UTC)
    owner_data = read(document("owners", quota_key))
    if owner_data.get("outstanding"):
        raise JobError(409, "outstanding_job")
    state = quota_state(owner_data, now)
    if limit - state["usedMs"] - state["reservedMs"] <= 0:
        details = {"resetAt": state["resetAt"].isoformat()} if state["resetAt"] else {}
        raise JobError(429, "audio_quota_exceeded", **details)
    if network and network_limit is not None:
        net_state = quota_state(read(document("networks", network)), now)
        if network_limit - net_state["usedMs"] - net_state["reservedMs"] <= 0:
            details = (
                {"resetAt": net_state["resetAt"].isoformat()}
                if net_state["resetAt"]
                else {}
            )
            raise JobError(429, "network_quota_exceeded", **details)


def rate_limit(transaction, key, limit, interval):
    now = datetime.now(UTC)
    ref = document("rates", key)
    state = read(ref, transaction)
    if not state or now >= state["expiresAt"]:
        state = {"count": 0, "expiresAt": now + interval}
    if state["count"] >= limit:
        retry_after = max(1, int((state["expiresAt"] - now).total_seconds()))
        raise JobError(429, "rate_limited", retryAfter=retry_after)
    state["count"] += 1
    transaction.set(ref, state)


def owned_job(owner, job_id):
    job = read(document("jobs", job_id))
    if not job or job["owner"] != owner:
        raise JobError(404, "job_not_found")
    if job.get("expiresAt") and job["expiresAt"] <= datetime.now(UTC):
        raise JobError(404, "job_not_found")
    return job


def list_jobs(owner, cursor=None):
    now = datetime.now(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    query = (
        database()
        .collection("jobs")
        .where(filter=FieldFilter("owner", "==", owner))
        .order_by("__name__")
    )
    if cursor:
        match = re.fullmatch(r"([0-9a-f]{64})\.([0-9]{16,17})", cursor)
        if not match:
            raise JobError(400, "invalid_cursor")
        try:
            snapshot_at = epoch + timedelta(microseconds=int(match[2]))
        except OverflowError as exc:
            raise JobError(400, "invalid_cursor") from exc
        if snapshot_at < now - timedelta(minutes=59) or snapshot_at > now + timedelta(
            seconds=60
        ):
            raise JobError(400, "invalid_cursor")
        query = query.start_after({"__name__": document("jobs", match[1])})
    else:
        probe = list(query.limit(1).stream(timeout=8))
        if not probe:
            return {"jobs": [], "nextCursor": None}
        read_time = probe[0].read_time
        snapshot_at = datetime(
            read_time.year,
            read_time.month,
            read_time.day,
            read_time.hour,
            read_time.minute,
            read_time.second,
            read_time.microsecond,
            tzinfo=UTC,
        )
    snapshots = list(query.limit(50).stream(timeout=8, read_time=snapshot_at))
    now = datetime.now(UTC)
    available = [snapshot.to_dict() for snapshot in snapshots]
    elapsed = snapshot_at - epoch
    stamp = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
    return {
        "jobs": [
            public_job(job)
            for job in available
            if not job.get("expiresAt") or job["expiresAt"] > now
        ],
        "nextCursor": f"{snapshots[-1].id}.{stamp}" if len(snapshots) == 50 else None,
    }


def require_budget(system, now):
    cost = system.get("jobReserveMicrousd", 0)
    remaining_budget = system.get("remainingMicrousd", 0)
    if (
        not system.get("enabled")
        or not system.get("endsAt")
        or system["endsAt"] <= now + QUEUE_AGE + (MAX_ATTEMPTS + 1) * LEASE
        or cost <= 0
        or not cost <= remaining_budget <= 275_000_000
    ):
        raise JobError(503, "admission_paused")


def admit(
    transaction,
    owner,
    limit,
    job_id,
    fingerprint,
    files,
    network=None,
    *,
    quota_key=None,
    network_limit=DEFAULT_NETWORK_QUOTA_MS,
):
    now = datetime.now(UTC)
    ledger_key = quota_key or owner
    job_ref = document("jobs", job_id)
    previous = read(job_ref, transaction)
    if previous:
        if previous["fingerprint"] != fingerprint:
            raise JobError(409, "idempotency_conflict")
        return previous

    owner_ref = document("owners", ledger_key)
    owner_data = read(owner_ref, transaction)
    system_ref = document("control", "admission")
    system = read(system_ref, transaction)
    if owner_data.get("outstanding"):
        raise JobError(409, "outstanding_job")
    state = quota_state(owner_data, now)
    remaining = limit - state["usedMs"] - state["reservedMs"]
    network_ref = document("networks", network) if network else None
    network_state = (
        quota_state(read(network_ref, transaction), now) if network_ref else None
    )
    network_remaining = (
        network_limit - network_state["usedMs"] - network_state["reservedMs"]
        if network_state
        else None
    )
    selected = []
    used = 0
    for item in files:
        item = dict(item)
        if item["status"] != "rejected":
            if item["durationMs"] > remaining - used:
                item.update(status="rejected", code="audio_quota_exceeded")
            elif (
                network_remaining is not None
                and item["durationMs"] > network_remaining - used
            ):
                item.update(status="rejected", code="network_quota_exceeded")
            else:
                used += item["durationMs"]
        selected.append(item)
    if used == 0:
        quota_codes = {
            f.get("code")
            for f in selected
            if f.get("code") in ("audio_quota_exceeded", "network_quota_exceeded")
        }
        status = 429 if quota_codes else 422
        details = {"files": public_files(selected)}
        if "audio_quota_exceeded" in quota_codes and state["resetAt"]:
            details["resetAt"] = state["resetAt"].isoformat()
        elif (
            "network_quota_exceeded" in quota_codes
            and network_state
            and network_state["resetAt"]
        ):
            details["resetAt"] = network_state["resetAt"].isoformat()
        raise JobError(status, "no_eligible_files", **details)
    if (
        system.get("queued", 0) >= QUEUE_LIMIT
        or system.get("queuedMs", 0) + used > QUEUE_AUDIO_MS
    ):
        raise JobError(503, "queue_full")

    require_budget(system, now)
    cost = system["jobReserveMicrousd"]
    remaining_budget = system["remainingMicrousd"]

    upload_refs = [
        document("uploads", f["id"]) for f in selected if f["status"] == "queued"
    ]
    for ref in upload_refs:
        upload = read(ref, transaction)
        if (
            upload.get("owner") != owner
            or upload.get("jobId")
            or upload.get("cleaning")
            or not upload.get("cleanupAt")
            or upload["cleanupAt"] <= now
        ):
            raise JobError(409, "upload_unavailable")
    job = {
        "id": job_id,
        "owner": owner,
        "quotaKey": ledger_key,
        "fingerprint": fingerprint,
        "files": selected,
        "audioMs": used,
        "status": "queued",
        "attempt": 0,
        "queuedAt": now,
        "dispatchAt": now,
        "queueDeadline": now + QUEUE_AGE,
    }
    if network:
        job["network"] = network
    for ref in upload_refs:
        transaction.update(ref, {"jobId": job_id, "cleanupAt": firestore.DELETE_FIELD})
    transaction.create(job_ref, job)
    transaction.set(
        owner_ref,
        {**state, "reservedMs": state["reservedMs"] + used, "outstanding": job_id},
    )
    if network_ref:
        transaction.set(
            network_ref,
            {**network_state, "reservedMs": network_state["reservedMs"] + used},
        )
    transaction.update(
        system_ref,
        {
            "queued": system.get("queued", 0) + 1,
            "queuedMs": system.get("queuedMs", 0) + used,
            "remainingMicrousd": remaining_budget - cost,
        },
    )
    return job


def public_files(files):
    return [
        {
            key: value
            for key, value in f.items()
            if key
            in {
                "id",
                "filename",
                "durationMs",
                "status",
                "code",
                "size",
            }
        }
        for f in files
    ]


def public_job(job):
    return {
        "id": job["id"],
        "status": job["status"],
        "files": public_files(job["files"]),
        "expiresAt": job.get("expiresAt"),
        "queuedAt": job.get("queuedAt"),
    }


def claim(transaction, job_id, token):
    now = datetime.now(UTC)
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    if job.get("status") not in ("queued", "running"):
        return None
    if job["status"] == "running" and job["leaseUntil"] > now:
        raise JobError(503, "worker_busy")
    system_ref = document("control", "admission")
    system = read(system_ref, transaction)
    owner_ref, owner = quota_account(job, transaction)
    network_ref, network = network_account(job, transaction)
    if (
        (job["status"] == "queued" and job["queueDeadline"] <= now)
        or job["attempt"] >= MAX_ATTEMPTS
        or (job["status"] == "running" and job["recoveryDeadline"] <= now)
    ):
        close_job(
            transaction,
            ref,
            job,
            owner_ref,
            owner,
            system_ref,
            system,
            now,
            "expired",
            network_ref,
            network,
        )
        return None
    if job["status"] == "queued":
        if system.get("active", 0) >= ACTIVE_LIMIT:
            raise JobError(503, "worker_capacity")
        transaction.update(
            system_ref,
            {
                "active": system.get("active", 0) + 1,
                "queued": system["queued"] - 1,
                "queuedMs": system["queuedMs"] - job["audioMs"],
            },
        )
    change = {
        "status": "running",
        "attempt": job["attempt"] + 1,
        "claim": token,
        "claims": [*job.get("claims", []), token],
        "leaseUntil": now + LEASE,
        "recoveryDeadline": job.get(
            "recoveryDeadline", now + (MAX_ATTEMPTS + 1) * LEASE
        ),
        "dispatchAt": now + LEASE,
    }
    transaction.update(ref, change)
    return {**job, **change}


def start_audio(transaction, job_id, token):
    now = datetime.now(UTC)
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    if (
        job.get("status") != "running"
        or job.get("claim") != token
        or job["leaseUntil"] <= now
    ):
        raise JobError(503, "claim_lost")
    if job.get("windowEnd"):
        return
    owner_ref, owner = quota_account(job, transaction)
    network_ref, network = network_account(job, transaction)
    reset = owner.get("resetAt")
    if reset is None or reset <= now:
        reset = now + WINDOW
        transaction.update(owner_ref, {"resetAt": reset, "usedMs": 0})
    change = {"windowEnd": reset}
    if network_ref:
        network_reset = network.get("resetAt")
        if network_reset is None or network_reset <= now:
            network_reset = now + WINDOW
            transaction.update(network_ref, {"resetAt": network_reset, "usedMs": 0})
        change["networkWindowEnd"] = network_reset
    transaction.update(ref, change)


def settle_file(transaction, job_id, token, file_id, result):
    now = datetime.now(UTC)
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    if (
        job.get("status") != "running"
        or job.get("claim") != token
        or job["leaseUntil"] <= now
    ):
        raise JobError(503, "claim_lost")
    file = next(f for f in job["files"] if f["id"] == file_id)
    if file["status"] != "queued":
        return
    owner_ref, owner = quota_account(job, transaction)
    network_ref, network = network_account(job, transaction)
    amount = file["durationMs"]
    file.update(result)
    transaction.update(ref, {"files": job["files"]})
    updates = {"reservedMs": owner["reservedMs"] - amount}
    reset = owner.get("resetAt")
    if (
        file["status"] == "completed"
        and reset
        and reset == job.get("windowEnd")
        and reset > now
    ):
        updates["usedMs"] = owner["usedMs"] + amount
    transaction.update(owner_ref, updates)
    if network_ref:
        net_updates = {"reservedMs": network["reservedMs"] - amount}
        net_reset = network.get("resetAt")
        if (
            file["status"] == "completed"
            and net_reset
            and net_reset == job.get("networkWindowEnd")
            and net_reset > now
        ):
            net_updates["usedMs"] = network["usedMs"] + amount
        if net_updates["reservedMs"] == 0:
            net_updates["cleanupAt"] = max(net_reset or now, now)
        transaction.update(network_ref, net_updates)


def close_job(
    transaction,
    ref,
    job,
    owner_ref,
    owner,
    system_ref,
    system,
    now,
    reason,
    network_ref=None,
    network=None,
):
    updates = {}
    if job["status"] == "queued":
        updates.update(
            queued=system["queued"] - 1, queuedMs=system["queuedMs"] - job["audioMs"]
        )
    else:
        updates["active"] = system["active"] - 1
    release = 0
    for file in job["files"]:
        if file["status"] == "queued":
            release += file["durationMs"]
            file.update(status="failed", code=reason)
    status = reason
    if any(file["status"] == "completed" for file in job["files"]):
        status = "completed"
    elif reason == "reconstruction_failed":
        status = "failed"
    change = {
        "files": job["files"],
        "status": status,
        "expiresAt": now + WINDOW,
        "cleanupAt": now,
        "dispatchAt": firestore.DELETE_FIELD,
    }
    transaction.update(ref, change)
    transaction.update(
        owner_ref,
        {
            "reservedMs": owner["reservedMs"] - release,
            "outstanding": firestore.DELETE_FIELD,
        },
    )
    transaction.update(system_ref, updates)
    if network_ref and release:
        reserved = network["reservedMs"] - release
        net_updates = {"reservedMs": reserved}
        if reserved == 0:
            net_updates["cleanupAt"] = max(network.get("resetAt") or now, now)
        transaction.update(network_ref, net_updates)
    return {**job, **change}


def finish(transaction, job_id, owner=None, token=None):
    now = datetime.now(UTC)
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    if owner is not None:
        if job.get("owner") != owner:
            raise JobError(404, "job_not_found")
        if job["status"] == "canceled":
            return job
        if job["status"] != "queued":
            raise JobError(409, "job_already_started")
    elif (
        job.get("status") != "running"
        or job.get("claim") != token
        or job["leaseUntil"] <= now
    ):
        raise JobError(503, "claim_lost")
    owner_ref, owner_data = quota_account(job, transaction)
    system_ref = document("control", "admission")
    system = read(system_ref, transaction)
    network_ref, network = network_account(job, transaction)
    reason = "canceled" if owner is not None else "reconstruction_failed"
    return close_job(
        transaction,
        ref,
        job,
        owner_ref,
        owner_data,
        system_ref,
        system,
        now,
        reason,
        network_ref,
        network,
    )


def expire(transaction, job_id):
    now = datetime.now(UTC)
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    queued_expired = job.get("status") == "queued" and job["queueDeadline"] <= now
    running_expired = (
        job.get("status") == "running"
        and job["leaseUntil"] <= now
        and (job["attempt"] >= MAX_ATTEMPTS or job["recoveryDeadline"] <= now)
    )
    if not (queued_expired or running_expired):
        return False
    owner_ref, owner = quota_account(job, transaction)
    system_ref = document("control", "admission")
    system = read(system_ref, transaction)
    network_ref, network = network_account(job, transaction)
    close_job(
        transaction,
        ref,
        job,
        owner_ref,
        owner,
        system_ref,
        system,
        now,
        "expired",
        network_ref,
        network,
    )
    return True


def retry_dispatch(transaction, job_id, expected, delay):
    ref = document("jobs", job_id)
    job = read(ref, transaction)
    if job.get("dispatchAt") == expected:
        transaction.update(ref, {"dispatchAt": expected + delay})
