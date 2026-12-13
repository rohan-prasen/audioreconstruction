## Why

One failing maintenance item currently prevents unrelated dispatch and cleanup. The fixed-size due query can repeatedly select the same failing records and starve later work.

## What Changes

- Continue independent maintenance work after an item or category fails, and return a retryable failure after the run.
- Advance bounded scans across runs so a failing first page cannot permanently starve later records.
- Preserve retries, ownership checks, retained outputs, and idempotent job accounting.

## Capabilities

### Modified Capabilities

- `cloud-run-reconstruction`: Isolate maintenance failures and ensure fair progress.

## Impact

GCP maintenance, Firestore scan checkpoints, tests and deployment guidance.
