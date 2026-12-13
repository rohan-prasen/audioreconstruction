## Why

Paginated job recovery currently combines independent reads, which can miss concurrent submissions and show inconsistent job states.

## What Changes

- Read every page of a listing at one Firestore snapshot time.
- Periodically refresh visible workspace history and refresh on focus.
- Keep expired jobs unavailable and preserve ownership checks and direct downloads.

## Capabilities

### Modified Capabilities

- `cloud-run-reconstruction`: Consistent paginated listings.
- `hosted-reconstruction`: Discover batches created on another device.

## Impact

GCP listing cursors, frontend history refresh, tests and API handoff.
