## Why

Keep the original Modal API available while preserving the Cloud Run implementation for a future deployment.

## What Changes

- Restore `packages/api` to its state immediately before PR #95.
- Preserve the Cloud Run ONNX service as the `audioreconstruction-gcp` uv workspace package.
- Configure the Cloud Run deployment command for at most two instances.

## Capabilities

### New Capabilities
- `inference-deployment`: Separate Modal and Cloud Run service packages.

### Modified Capabilities

## Impact

Python workspace, deployment documentation, dependency lock and server tests.
