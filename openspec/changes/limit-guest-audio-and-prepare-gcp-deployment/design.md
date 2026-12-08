## Context

The public CPU interface admits owned jobs; Cloud Tasks invokes a private GPU worker. Firestore transactions maintain owner reservations and job lifecycle. There has been no deployment or live user migration.

## Goals / Non-Goals

**Goals:** Keep allowance accounting consistent across concurrent guests, retries and window rollover. Make the existing infrastructure deployable with clear console guidance.

**Non-Goals:** New API versions, public worker access, frontend implementation, live deployment or a new identity provider.

## Decisions

- Keep the existing architecture: both identities share the public interface and private worker. A GPU-backed public interface would wake the GPU for status and authentication traffic.
- Extend the existing Firestore accounting lifecycle, keeping guest and network checks, reservations and job admission in one transaction. Reuse the established lifecycle rather than introduce a speculative adapter. Capture a privacy-conscious keyed network identifier and its window association on each job so settlement, retries and release cannot affect a later window.
- Start each network window at its first reconstruction start; queued reservations reduce available capacity before the clock starts. Keep outstanding reservations associated with their original window through expiry or rollover; test transitions and concurrency explicitly.
- Use the verified submission IP, failing closed if the trusted client address cannot be established. Avoid trusting arbitrary client-supplied forwarding headers; verify the actual Cloud Run ingress and proxy topology in staging.
- Configure `FIRESTORE_DATABASE=audioreconstruction-db` for both runtimes. Document `asia-southeast1`, Artifact Registry `audioreconstruction`, queue `reconstruction`, Azure transfers, Clerk and the frontend origin without its `/app` path. Keep project-specific identifiers configurable and secrets out of source control.
- Preserve the worker quota preflight, private invocation, startup checks and spending controls. Explain the necessary Console steps and script inputs, including required IAM and deployment verification.

## Risks / Trade-offs

- Shared networks can exhaust the 30-minute allowance for unrelated guests; changing IP can evade it. Explain both limits and errors to users.
- Forwarded IP parsing can be spoofed or misidentified if ingress changes; verify the trusted hop before admission is enabled.
- Staging resource names and regional quota availability are user-provided and require live verification. A budget reserve and alerts do not guarantee a maximum invoice.
- Queued jobs spanning a window rollover can double-charge or release the wrong balance if not associated with their original window; cover these transitions with emulator tests.

## Migration Plan

No existing deployment needs migration. Deploy to staging with admission closed, verify resources and end-to-end behavior, then configure budget and open admission. Revert the revision and close admission if verification fails; retain Firestore state for investigation.
