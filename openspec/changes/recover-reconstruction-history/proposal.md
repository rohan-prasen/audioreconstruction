## Why

Listeners cannot reliably recover retained batches after signing back in or using another device because the workspace remembers only one browser-local job ID.

## What Changes

- List all unexpired jobs owned by the current account or guest identity.
- Restore active and completed batches in the workspace and obtain download URLs only on demand.
- Preserve the existing 24-hour retention and separate guest ownership.

## Capabilities

### Modified Capabilities

- `cloud-run-reconstruction`: List owned, unexpired jobs.
- `hosted-reconstruction`: Recover all available batches by identity.

## Impact

Cloud Run API, Firestore queries, and hosted workspace. Existing jobs remain eligible.
