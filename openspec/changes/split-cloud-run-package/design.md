## Context

PR #95 replaced the Modal/PyTorch API with a Cloud Run/ONNX implementation. Both need independent import names to coexist.

## Goals / Non-Goals

Preserve each implementation and its deployment path; do not deploy either service.

## Decisions

Restore the pre-PR API tree and copy the Cloud Run implementation into `packages/gcp` as the `gcp` module. Retain its existing container and Modal entrypoints, adjusted to the new import. Use the existing Cloud Run deploy command with `--max=2`.

## Risks / Trade-offs

The two implementations remain separate and changes to their shared behavior must be applied independently.
