## MODIFIED Requirements

### Requirement: Atomic audio allowance
The service SHALL allow 10 audio minutes for each guest and 100 audio minutes for each account in a 24-hour window anchored at the first reconstruction start. Checks, reservations, accepted jobs, and the one-outstanding-submission rule SHALL remain consistent across concurrent API replicas. Successful files consume their validated audio duration. Queued cancellations, expired work, and terminally failed files SHALL release their unused reservations exactly once. Retries SHALL reuse existing reservations.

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
- **THEN** the first response reports 10 minutes remaining, the second reports 5 minutes remaining and five reserved, and both report zero used and a null reset time

#### Scenario: An account views quota across devices
- **WHEN** the same signed-in account checks quota from another device after a file finishes
- **THEN** it sees the same committed balance, used duration, and reset timestamp

## ADDED Requirements

### Requirement: Shared network guest allowance
The service SHALL limit guests sharing a submission IP to 30 audio minutes per 24-hour window beginning at the first guest reconstruction start for that IP. The system SHALL use a verified client IP, bind the admitted job to its submission IP and atomically reserve against both guest and IP allowances. Successful files SHALL consume both allowances; cancellation, expiry and terminal failure SHALL release unused reservations exactly once. Retries SHALL reuse reservations and settlement SHALL remain associated with the original windows across rollover. Account usage SHALL NOT consume the shared guest IP allowance. Failure to reliably identify the client IP or atomically check both balances SHALL prevent guest admission.

#### Scenario: Concurrent guests share an IP
- **WHEN** multiple guests simultaneously submit work whose combined duration would exceed the network allowance
- **THEN** their accepted reservations and used durations cannot exceed 30 audio minutes in the shared window

#### Scenario: Network changes after submission
- **WHEN** a guest submits on one network and later changes networks
- **THEN** the job settles against the submission network while future submissions use their own submission IP

#### Scenario: Network allowance is exhausted
- **WHEN** a guest has individual allowance left but their submission IP has insufficient shared allowance
- **THEN** eligible files that fit both balances are admitted in order and other files are reported as rejected for the network allowance

### Requirement: Shared reconstruction access and deployment guidance
Guests and authenticated accounts SHALL use the same public reconstruction interface and GPU worker. Swagger documentation SHALL describe bearer credentials, the guest and account allowances, the shared network limit, and relevant quota errors. Deployment guidance SHALL cover the named Firestore database, Singapore resources, Azure storage and Vercel frontend configuration, the private worker and operational safeguards without changing the API version.

#### Scenario: Guest reconstructs audio
- **WHEN** a guest submits an eligible MP3 using a valid guest credential
- **THEN** the job is dispatched through the same GPU reconstruction path used by an account holder
