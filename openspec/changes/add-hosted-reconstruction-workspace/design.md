## Context

The hosted app is a Vite SPA. The public API has direct Azure transfers and lookup by job ID. The workspace inherits the visual system in apps/app/DESIGN.md.

## Goals / Non-Goals

Support first-run identity choice and the full select, submit, track and collect loop. Playback and cross-device history are outside this release.

## Decisions

Use one workspace with the uploader and the current or latest batch. A running batch takes priority over the uploader. Once terminal, the uploader returns and results stay directly available below it. Store the pending submission and batch references per Clerk user or guest identity. Reuse the submission key and upload IDs after uncertain outcomes. Poll the active batch with visibility and server backoff.

## Risks / Trade-offs

Browser storage is needed for refresh recovery. The backend validates ownership and file eligibility.
