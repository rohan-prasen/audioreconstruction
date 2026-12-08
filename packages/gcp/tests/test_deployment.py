import os
import subprocess
from pathlib import Path


def test_worker_deployment_requires_quota_and_sets_named_database(tmp_path):
    script = Path(__file__).resolve().parents[1] / "deploy-worker.sh"
    log = tmp_path / "calls"
    gcloud = tmp_path / "gcloud"
    gcloud.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALL_LOG"\nprintf "{}\\n"\n')
    gcloud.chmod(0o755)
    jq = tmp_path / "jq"
    jq.write_text('#!/bin/sh\ncat >/dev/null\nexit "${QUOTA_RESULT:-0}"\n')
    jq.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "CALL_LOG": str(log),
        "PROJECT_ID": "test",
        "WORKER_IMAGE": "image",
        "WORKER_ACCOUNT": "worker@example.com",
    }
    result = subprocess.run(
        [str(script)], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    calls = log.read_text()
    assert "--region=asia-southeast1" in calls
    assert "FIRESTORE_DATABASE=audioreconstruction-db" in calls
    assert "--no-allow-unauthenticated" in calls and "--max=3" in calls
    log.write_text("")
    result = subprocess.run(
        [str(script)],
        env={**env, "QUOTA_RESULT": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "run deploy" not in log.read_text()
