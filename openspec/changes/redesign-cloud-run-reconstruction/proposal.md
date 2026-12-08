## Why

The Cloud Run reconstruction API ties each file to a live HTTP request and has no shared quota or admission state. Users need durable multi-file reconstruction with predictable allowances, while the service needs to scale down to zero and control spending under public load.

## What Changes

- **BREAKING** for Cloud Run clients. Replace synchronous reconstruction with a versioned job API for direct Azure upload, submission, per-file status, queued cancellation, and download. Prepare a browser integration for staging before production cutover.
- Give guests 50 audio minutes per 24-hour window with up to five MP3s of five minutes each. Give Clerk accounts 100 audio minutes with up to seven MP3s of seven minutes each. Open the window on the first reconstruction start, enforce reservations atomically in Firestore, and expose each caller's remaining allowance through a dedicated endpoint.
- Bound waiting work and cap active reconstruction at 16 distinct users globally. Preserve accepted work across client disconnects and worker restarts. Scale private L4 workers from zero with a hard maximum of three and preserve ONNX warmup before readiness.
- Pause new admission before the 90-day US$275 gross spend ceiling and retain headroom for accepted work. Measure GPU utilization and queue timing on L4 hardware before production cutover.
- Make the GCP package Cloud Run-only. Keep the original API and its Modal deployment path in `packages/api`.

## Capabilities

### New Capabilities

- `cloud-run-reconstruction`: Cloud Run job API, Clerk and guest ownership, atomic audio allowances, admission, retention, and operating limits.

### Modified Capabilities

The existing `inference-deployment` delta from the package split is complete but remains unarchived. This change supersedes its Cloud Run instance-count and dual-entrypoint decisions. Consolidate the deployment requirements through OpenSpec when they enter the canonical specs.

## Impact

Cloud Run deployment, Docker image and startup, FastAPI contract, staged browser integration, Firestore, Cloud Tasks, Azure Blob Storage, quota and spending controls, and L4 observability.

Tracked in [Linear ENGG-69](https://linear.app/genesislabb/issue/ENGG-69/redesign-cloud-run-audio-reconstruction-with-atomic-audio-quotas).
