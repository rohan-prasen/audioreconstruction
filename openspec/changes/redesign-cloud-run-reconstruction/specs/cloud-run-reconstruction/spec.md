## Purpose

Provide durable MP3 reconstruction on Cloud Run with account and guest audio allowances, bounded public admission, and controlled GPU spending.

## ADDED Requirements

### Requirement: Owned upload and job resources
The API SHALL support server-issued browser guest identities and verified Clerk account identities. All valid Clerk accounts qualify. Account allowances apply across devices. Guest issuance SHALL be rate limited by a trusted client IP signal. Upload authorizations, job state, cancellations, and result access SHALL be scoped to the owner. An invalid Clerk credential SHALL be rejected.

#### Scenario: A caller presents another owner's job or upload ID
- **WHEN** a caller reads or changes a resource it does not own
- **THEN** the API refuses access without confirming whether the resource exists

### Requirement: MP3 validation and partial admission
The service SHALL permit at most five MP3s of at most five minutes each in a guest submission and at most seven MP3s of at most seven minutes each in an account submission. It SHALL require an MP3 filename and verified MP3 audio, enforce its byte limit, and measure duration from the uploaded audio. Given a submission within the file count limit, it SHALL consider files in upload order, queue eligible files that fit the available allowance, and report individual rejection reasons.

#### Scenario: Mixed validity and remaining allowance
- **WHEN** a submission includes a corrupt MP3, a non-MP3, and valid files whose combined duration exceeds the remaining allowance
- **THEN** the service rejects invalid files, admits valid files in order as they fit, and reports every skipped file before reconstruction

#### Scenario: A signed upload changes after validation
- **WHEN** an upload is changed before a worker reads it
- **THEN** the worker cannot reconstruct the replacement bytes against the original validation and reservation

### Requirement: Atomic audio allowance
The service SHALL allow 50 audio minutes for each guest and 100 audio minutes for each account in a 24-hour window anchored at the first reconstruction start. Checks, reservations, accepted jobs, and the one-outstanding-submission rule SHALL remain consistent across concurrent API replicas. Successful files consume their validated audio duration. Queued cancellations, expired work, and terminally failed files SHALL release their unused reservations exactly once. Retries SHALL reuse existing reservations.

#### Scenario: Duplicate requests and simultaneous admission
- **WHEN** a caller repeats a submission with the same idempotency key or races two distinct submissions against the same balance
- **THEN** identical retries recover the original outcome, at most one submission is outstanding, and the total reservation cannot exceed the allowance

#### Scenario: First start and window expiry
- **WHEN** a user submits work that waits in the queue and eventually begins reconstruction
- **THEN** the window opens at the first start, ends 24 hours later, and a later completion cannot charge a newer window

#### Scenario: Quota state is unavailable
- **WHEN** the service cannot confirm quota and commit admission atomically
- **THEN** it returns a temporary service error without accepting the job

### Requirement: Caller quota visibility
The API SHALL expose `GET /api/v1/audio-quota` to guests and authenticated accounts. It SHALL return the caller's limit, used, reserved, and remaining audio durations in milliseconds and the UTC reset time, or null before the window starts. The endpoint SHALL use the same committed state as admission and SHALL neither accept an arbitrary owner identifier nor start or extend a quota window.

#### Scenario: A guest views quota before and after acceptance
- **WHEN** a guest with a fresh allowance reads quota before queueing a five-minute file and again after acceptance but before reconstruction
- **THEN** the first response reports 50 minutes remaining, the second reports 45 minutes remaining and five reserved, and both report zero used and a null reset time

#### Scenario: An account views quota across devices
- **WHEN** the same signed-in account checks quota from another device after a file finishes
- **THEN** it sees the same committed balance, used duration, and reset timestamp

### Requirement: Bounded durable reconstruction queue
The service SHALL expose accepted submissions as asynchronous, owned job resources with per-file outcomes. It SHALL bound waiting submissions and queued audio, and limit reconstruction to 16 distinct users across workers. Work SHALL survive a browser disconnect and recover from a worker restart with bounded retries. A full queue SHALL return HTTP 503 with Retry-After. Queued work SHALL be cancelable. Running work SHALL finish or reach a terminal failure.

#### Scenario: All reconstruction slots are occupied
- **WHEN** an eligible seventeenth owner submits a job and waiting capacity remains
- **THEN** the job is queued and cannot start until a slot is available

#### Scenario: A worker fails or receives a duplicate delivery
- **WHEN** the original worker stops or a dispatch is delivered more than once
- **THEN** recoverable files remain eligible for bounded retry and each file's quota and published result can settle only once

### Requirement: Direct Azure transfers and retention
The service SHALL retain direct signed Azure uploads and downloads. Owners SHALL be able to obtain short-lived download URLs for 24 hours after completion. Source blobs SHALL be removed after terminal processing and any retry, and abandoned uploads SHALL expire after one hour.

#### Scenario: An owner returns to a completed job
- **WHEN** the owner requests a download within the 24-hour result window
- **THEN** the service can issue a fresh URL whose expiry is no later than the end of that window

### Requirement: GPU autoscaling and spend limit
The Cloud Run worker SHALL scale from zero on demand with one L4 per instance and an absolute deployment ceiling of three L4s, including during rollouts and bursts. Readiness SHALL require successful model warmup. The service SHALL pause new admission with sufficient headroom to finish accepted jobs within a US$275 gross 90-day spend ceiling for the new stack, including associated storage and network costs. Public upload authorization and status traffic SHALL be served without waking a GPU.

#### Scenario: Capacity ceiling cannot be verified
- **WHEN** a target deployment cannot establish an enforceable three-L4 allocation ceiling
- **THEN** the GPU deployment is blocked

#### Scenario: Sustained representative work and spend pressure
- **WHEN** the service processes a measured workload with enough queued work to feed active GPUs
- **THEN** production verification targets at least 80% average active GPU utilization and records cold-start, queue, and processing latency
- **AND** admission closes before the budget reserve for accepted work is consumed

### Requirement: Legacy Modal independence
The Cloud Run package SHALL only provide a Cloud Run deployment. The original API SHALL retain its independent Modal deployment and existing contract.

#### Scenario: Browser migration
- **WHEN** the new asynchronous client integration is staged and verified
- **THEN** the production rollout can cut over explicitly while the original client and API remain available for rollback
