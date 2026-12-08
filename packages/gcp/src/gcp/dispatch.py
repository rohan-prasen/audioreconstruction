"""Deliver committed jobs and reconcile missed delivery and storage cleanup."""

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore, tasks_v2
from google.cloud.firestore_v1.base_query import FieldFilter

from . import blob_storage as blobs
from . import job_audio, jobs

logger = logging.getLogger(__name__)
DELIVERY_DEADLINE = 900


@lru_cache
def task_client():
    return tasks_v2.CloudTasksClient()


def enqueue(job):
    if "dispatchAt" not in job or job["status"] not in ("queued", "running"):
        return
    schedule = job["dispatchAt"]
    queue = os.environ["TASK_QUEUE"]
    worker = os.environ["WORKER_URL"].rstrip("/")
    name = f"{queue}/tasks/{job['id']}-{job['attempt']}"
    try:
        task_client().create_task(
            parent=queue,
            task={
                "name": name,
                "schedule_time": schedule,
                "dispatch_deadline": {"seconds": DELIVERY_DEADLINE},
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": worker + "/internal/reconstruct",
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"id": job["id"]}).encode(),
                    "oidc_token": {
                        "service_account_email": os.environ["TASK_INVOKER"],
                        "audience": worker,
                    },
                },
            },
            timeout=5,
        )
    except AlreadyExists:
        pass


def due(collection, field, now):
    return (
        jobs.database()
        .collection(collection)
        .where(filter=FieldFilter(field, "<=", now))
        .order_by(field)
        .limit(64)
        .stream(timeout=8)
    )


def clean_upload(transaction, ref, owner_job=None):
    upload = jobs.read(ref, transaction)
    if not upload or upload.get("jobId") != owner_job:
        return False
    if owner_job is None and upload.get(
        "cleanupAt", datetime.max.replace(tzinfo=UTC)
    ) > datetime.now(UTC):
        return False
    transaction.update(ref, {"cleaning": True})
    return upload


def remove_upload(file_id, job_id=None):
    ref = jobs.document("uploads", file_id)
    upload = jobs.atomic(clean_upload, ref, job_id)
    if upload:
        job_audio.delete(blobs.UPLOAD_CONTAINER, file_id + ".mp3")
        expires = upload.get("sasExpiresAt")
        if expires and expires > datetime.now(UTC):
            ref.update({"jobId": firestore.DELETE_FIELD, "cleanupAt": expires})
        else:
            ref.delete()


def remove_outputs(job, keep_completed):
    for file in job["files"]:
        for token in job.get("claims", []):
            blob = job_audio.output_name(job["id"], file["id"], token)
            if not keep_completed or blob != file.get("output"):
                job_audio.delete(blobs.OUTPUT_CONTAINER, blob)


def clean_network(transaction, ref, now):
    network = jobs.read(ref, transaction)
    if (
        network
        and not network.get("reservedMs", 0)
        and network.get("cleanupAt", now + timedelta(seconds=1)) <= now
    ):
        transaction.delete(ref)


def maintain():
    now = datetime.now(UTC)
    for snapshot in due("networks", "cleanupAt", now):
        jobs.atomic(clean_network, snapshot.reference, now)
    for snapshot in due("jobs", "dispatchAt", now):
        job = snapshot.to_dict()
        if jobs.atomic(jobs.expire, job["id"]):
            continue
        enqueue(job)
        jobs.atomic(
            jobs.retry_dispatch, job["id"], job["dispatchAt"], timedelta(minutes=2)
        )
    for snapshot in due("uploads", "cleanupAt", now):
        remove_upload(snapshot.id)
    for snapshot in due("jobs", "cleanupAt", now):
        job = snapshot.to_dict()
        for file in job["files"]:
            remove_upload(file["id"], job["id"])
        remove_outputs(job, keep_completed=True)
        snapshot.reference.update({"cleanupAt": firestore.DELETE_FIELD})
    for snapshot in due("jobs", "expiresAt", now):
        job = snapshot.to_dict()
        remove_outputs(job, keep_completed=False)
        for file in job["files"]:
            remove_upload(file["id"], job["id"])
        snapshot.reference.delete()
