## Context

[PR #95](https://github.com/rohan-prasen/audioreconstruction/pull/95) introduced ONNX Runtime CUDA, dynamic segment batches of up to eight, a readiness warmup, and a container with the exported model. [PR #102](https://github.com/rohan-prasen/audioreconstruction/pull/102) restored the original Modal package and copied the Cloud Run implementation into its own package with a documented two-instance maximum. Today the Cloud Run request owns the full reconstruction, and its segment queue and IP-based limiter live in the process. Cloud Run concurrency of 16 is an HTTP setting per instance.

## Goals / Non-Goals

- Keep public traffic and Azure validation off L4 workers. Give the quota and job module one transaction boundary for high-level state changes, and keep platform delivery and audio reconstruction at separate seams.
- Preserve CUDA warmup, dynamic batching, reconstructed FLAC and input metadata behavior. Keep the original Modal API and its deployment independent. Exclude paid tiers and a live cutover from the initial implementation.

## Decisions

### Admission and quota

Use Firestore Standard in GCP as the authoritative store for owner balances, job state, dispatch intent, and capacity. A transaction checks the owned upload identities, idempotency record, outstanding job, current window, queue capacity, and spend reservation before committing admission and the dispatch intent. Verify Azure content before entering the transaction and pin the verified blob version with an ETag or immutable version. Use integer audio duration derived from validated audio, without rounding files up to whole minutes. Store reservation and window IDs so a retry or late completion cannot affect another window. A worker opens the window in the first-start transaction. A contested or unavailable transaction fails closed. Use verified Clerk subjects for accounts, server-issued opaque guest credentials for guests, and a separate issuance limit using trusted ingress IP information.

### Dispatch and reconstruction

Use a CPU-only public FastAPI service and an IAM-protected Cloud Run GPU service. Cloud Tasks carries only job identifiers. Its authenticated HTTP delivery wakes a GPU from zero. Keep dispatch intent in the acceptance transaction and reconcile committed intents that were never delivered. Use stable task identities, durable per-file checkpoints, and fenced claims for safe redelivery. Hold a global slot while a job is actively reconstructing and release it on terminal completion or safe recovery. Disallow a stale attempt from publishing and prevent overlapping active claims during lease recovery. Keep the ONNX warmup and in-process segment batching. Bound decoded buffers and use a fair feed of ready files so a single long file or submission cannot fill the segment queue ahead of every other user.

A Redis polling loop would need a separate wake-up and recovery mechanism. Keeping the public and GPU interfaces in the same deployment would let public reads and uploads cause billable GPU cold starts. Basic Memorystore with Lua would satisfy atomic admission but requires fixed provisioned spend and additional recovery for authoritative state. The user selected Firestore to keep quota and durable job state in the same transaction on GCP.

### HTTP contract

Use a versioned resource interface with owner-scoped IDs and a consistent error envelope. Document the complete contract in OpenAPI.

| Request | Success behavior |
| --- | --- |
| `POST /api/v1/guest-sessions` | `201` creates a browser guest credential. |
| `POST /api/v1/uploads` | `201` issues short-lived upload URLs for the declared files. |
| `POST /api/v1/reconstruction-jobs` | `202` with `Location` after atomic acceptance, including per-file admission outcomes. Require an idempotency key. |
| `GET /api/v1/reconstruction-jobs/{job-id}` | `200` with queued, running, or terminal status and per-file outcomes. |
| `POST /api/v1/reconstruction-jobs/{job-id}/cancel` | `200` with the canceled job, also returned for an identical repeat. |
| `GET /api/v1/reconstruction-jobs/{job-id}/files/{file-id}/download` | `200` with a fresh signed URL bounded by result expiry. |
| `GET /api/v1/audio-quota` | `200` with the caller's `limitMs`, `usedMs`, `reservedMs`, `remainingMs`, and UTC `resetAt` or null. No owner ID is accepted. |

The quota read uses the same committed state and window rules as admission. Queued reservations immediately reduce the available balance. The response uses `Cache-Control: private, no-store`, and reading it does not start a window.

Use `401` for an invalid credential, `404` for absent or foreign resources, `409` for conflicting idempotency payloads or state, `422` for invalid input, `429` for quota or request-rate exhaustion, and `503` with `Retry-After` for capacity, budget pause, or transient admission unavailability. For partial acceptance, report skipped files on the accepted job. Preserve the existing 25 MiB per-file safety limit as a proposal default. Apply short SAS lifetimes, preserve Azure as the direct transfer path, enforce expiry at the API, and reconcile physical deletion with a cleanup task. Read production secrets via Secret Manager.

### Capacity and spend

Use zero minimum for the L4 service and service-level maximum three. Google documents temporary instance-limit overshoot. Deploy in one approved region and project only after verifying a regional L4 allocation ceiling of three across all allowed GPU deployment paths, with a single GPU per instance. Keep the deployment blocked if the ceiling cannot be established. Allow scaling directly to the load required. Calibrate dispatch and per-instance concurrency from real L4 performance. The platform scales on CPU and request concurrency while the 80% utilization target is a measured outcome.

Reserve a conservative allowance for accepted work and quantify fixed and variable charges across Cloud Run instance lifetime, CPU API, Firestore, Cloud Tasks, Azure storage and network, and logging. Include startup, idle retention, bounded retries, and costs that continue after closing intake. Pause new admissions before the reserve is exhausted, preserve a recovery path for accepted work, and use provider billing alerts and reconciliation as secondary controls. A provider budget alert can lag and does not cap charges.

## Risks / Trade-offs

- Simultaneous requests can contend on shared quota and capacity records. Keep transactions short, rate limit polling, and verify contention and duplicate requests at the expected burst size.
- Runtime timeouts can lead to overlapping attempts or duplicate output. Calibrate worker request deadlines below platform delivery limits with cleanup headroom, make retry ownership explicit, and verify stale attempts cannot commit. A queue expiry applies to work that has not begun.
- Cross-cloud transfer, decoding, FLAC encoding, and full-file segment enqueueing can starve the GPU or inflate memory. Measure each stage, queue age, GPU utilization, batch sizes, and billable instance time with mixed file sizes and valid inputs.
- The finance guard is only as conservative as its estimates. If a defensible reserve for fixed charges and remaining work cannot fit, postpone production admission.

## Migration Plan

1. Verify project, Azure region and CORS, Clerk configuration, Firestore location, Cloud Tasks reachability, and the L4 allocation ceiling. Keep the original Modal endpoint available.
2. Stage the versioned CPU API, private GPU worker, and browser integration. Verify owner isolation, concurrent quota reservations, queue recovery, expiry, signed transfers, and output metadata.
3. Run a separately authorized L4 verification using cold starts and a burst of 16 active owners plus waiting work. Measure p95 queue wait and completion, utilization per active GPU, cost per completed audio minute, and service behavior at zero and maximum capacity. Set queue and worker timeout values from these results.
4. Cut over only with explicit production authorization. On rollback, pause new Cloud Run admissions, let already accepted work finish, preserve its download window, and route new browser traffic back to the original API.
5. Resolve the completed package-split delta before synchronizing the new canonical requirements, so the old two-instance guide and retained GCP Modal entrypoint cannot be reintroduced by archival order.

## Decision ledger

| Discussion | Resolution |
| --- | --- |
| Initial compute quotas and clock | Replaced 15/60 compute minutes with 50/100 audio minutes. Validated audio duration is the unit. The first reconstruction start opens an exact 24-hour window, with reservations made at admission. |
| Guest and account access | All valid Clerk accounts qualify. Browser-scoped identity and IP-based issuance limits for guests were approved. No organization gate, subscription, or further product questions on identity. |
| Concurrency | One outstanding submission per owner, up to 16 distinct reconstructing owners, and a bounded waiting queue. Uploads and reads use separate limits. |
| Job delivery and browser migration | Durable jobs and per-file status were approved. Stage browser integration before any live cutover. This is the working interpretation of the earlier combined answer. |
| Budget | Pause intake with headroom for accepted jobs. Treat US$275 as gross 90-day spend for the new stack and omit legacy Modal from that budget. |
| GPU scale | Prior two-instance launch recommendation was superseded. Allow zero to three, including direct burst scaling, and fail if the three-L4 ceiling cannot be enforced. Maintain fast readiness and measure the 80% utilization target. |
| Timing | The user deferred fixed queue and worker timings until L4 data exists. The earlier 60-second p95 and five-minute wait were proposals and are not requirements. Keep queue length, audio backlog, retries, and waiting age bounded. |
| Partial acceptance | MP3 only. Process eligible files as they fit the remaining balance in upload order. Report skipped files individually. |
| Azure and retention | Retain Azure SAS with existing secret inputs. Results are available for 24 hours after completion. Clean up source audio after terminal processing and expire abandoned uploads after one hour. |
| Cancellation | Cancel queued work and release its reservation. Let running work reach its per-file results. |
| Atomic GCP store | User chose option B, Firestore transactions, after comparing it with Redis Lua on Memorystore. No separate Redis deployment is planned. |
| Quota visibility | The user requested a dedicated endpoint that returns remaining allowance for both guests and signed-in users. The response also exposes used and reserved durations and the reset time. |

## Open Questions

- The target project, deployment region, enforceable quota, and live Azure configuration still need verification. The configured local project showed no Cloud Run services during discovery.
- L4 throughput, cold start, cost per completed audio minute, and safe timeout and queue settings are unmeasured. Synchronize those settings with the deployment guide after authorized verification.

## References

- [Linear ENGG-69](https://linear.app/genesislabb/issue/ENGG-69/redesign-cloud-run-audio-reconstruction-with-atomic-audio-quotas)
- [Firestore transactions](https://firebase.google.com/docs/firestore/manage-data/transactions) · [Firestore pricing](https://cloud.google.com/firestore/pricing)
- [Cloud Tasks with Cloud Run](https://docs.cloud.google.com/run/docs/triggering/using-tasks) · [Cloud Run maximum-instance limits](https://docs.cloud.google.com/run/docs/configuring/max-instances-limits) · [Cloud Run GPU scaling](https://docs.cloud.google.com/run/docs/configuring/services/gpu-best-practices)
- [Cloud Run pricing](https://cloud.google.com/run/pricing) · [Cloud Billing budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets) · [Azure blob version checks](https://learn.microsoft.com/azure/storage/blobs/concurrency-manage)
