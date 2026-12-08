## 1. Atomic admission and public API

- [x] 1.1 Implement guest issuance and Clerk account verification. Verify that identities remain scoped to their owner and invalid Clerk credentials are rejected.
- [x] 1.2 Implement owned Azure upload authorizations and MP3 validation with immutable input identity. Verify the file count, content, duration, and byte boundaries and per-file rejection reasons.
- [x] 1.3 Implement Firestore admission, reservations, idempotency, first-start windows, and capacity accounting. Verify concurrent contenders cannot overspend quota or exceed queue bounds.
- [x] 1.4 Implement and document the versioned job, cancellation, download, and quota endpoints. Verify OpenAPI and the quota read for guest and account callers, including immediate reservation visibility and a null reset time before first start.

## 2. Dispatch and reconstruction

- [x] 2.1 Implement durable dispatch intent and authenticated Cloud Tasks delivery to the private GPU worker. Verify accepted work can start from zero and recover from a missed dispatch or duplicate delivery.
- [x] 2.2 Implement global reconstruction slots, fenced worker ownership, per-file recovery, and settlement. Verify the seventeenth active owner waits and worker failure cannot double-charge, double-publish, or strand reservations.
- [x] 2.3 Preserve ONNX CUDA readiness, dynamic batching, FLAC and metadata handling. Verify behavior under mixed MP3 sizes and measure starvation and buffering under load when authorized.
- [x] 2.4 Implement scoped download links and storage cleanup. Verify expiry, queued cancellation, abandoned uploads, and preservation of source blobs during retry.

## 3. Deployment and staging

- [x] 3.1 Configure the CPU API, private GPU deployment, and provider connections. Verify the deployment procedure blocks when the three-L4 ceiling cannot be established. Remove the GCP package's Modal entrypoint and verify the legacy Modal package keeps its deployment contract.
- [x] 3.2 Implement spend admission, conservative reservations, and monitoring. Verify admission pauses with enough modeled headroom for accepted jobs and publish the accounting assumptions.
- [x] 3.3 Stage the browser integration for owned jobs, partial acceptance, status, quota, cancellation, and downloads. Verify the staged client uses the versioned contract and document cutover and rollback.
- [ ] 3.4 With authorization, verify cold start, scale from zero, burst handling, billing assumptions, and the 80% sustained L4 target. Record workload, timings, utilization, and queue limits before a separate production cutover.
