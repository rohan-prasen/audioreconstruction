## Why

Give listeners a hosted workspace to turn one or more MP3 tracks into downloadable FLACs using the public GCP API.

## What Changes

- Offer Clerk sign-in or guest access before the workspace.
- Show allowance, file selection, upload and batch status, and individual download actions.
- Restore active and recent batches in the browser under the submitting identity.

## Capabilities

### New Capabilities

- `hosted-reconstruction`: Browser-based MP3 submission and FLAC collection.

### Modified Capabilities

None.

## Impact

The Vite app and shared UI. The GCP endpoints and deployment remain unchanged.
