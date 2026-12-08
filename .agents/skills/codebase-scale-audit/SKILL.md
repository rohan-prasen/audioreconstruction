---
name: codebase-scale-audit
description: Run a collaborative full-stack scaling and bottleneck audit with grill-me and grill-with-docs, track each phase in Linear, preserve every decision in OpenSpec, and complete the approved delivery lifecycle.
example-prompt: Audit this codebase for its path from 1 to 100K users and carry the agreed work through OpenSpec and Linear.
---

# Codebase scale audit and delivery

Use this skill when the user wants to assess an existing codebase for growth, scaling, or full-stack bottlenecks and carry the agreed work through implementation.

## 1. Establish scope and constraints

- Read the user and repository instructions first. Follow the repo's existing OpenSpec, architecture, issue-tracker, testing, and delivery conventions.
- Confirm the repo path from available context. Inspect files and runtime configuration read-only unless the user explicitly authorizes edits. Do not run tests, benchmarks, builds, or deploys unless asked.
- Record the target scale as a measurable workload: registered or active users, activity rate, peak concurrent jobs/requests, payload sizes, latency and availability goals, and growth horizon. Ask the user only for decisions that cannot be derived from the repo or other available evidence.
- Map the user-facing flows and their full stack: clients, app/API entry points, queues/workers, storage, databases, compute/model inference, deployment, observability, and operational limits. Distinguish observed facts from assumptions and unknowns.

## 2. Grill to shared understanding

- Run `grill-me` first, then `grill-with-docs`. Both use frontier rounds: ask all currently answerable decision questions together, include a recommendation for each, and defer dependent questions to later rounds. `grill-with-docs` also resolves domain language and ADR-worthy decisions; draft required documentation changes when repository write access is restricted.
- Never ask the user to supply facts available from code, docs, configuration, history, or connected tools.
- Keep a decision ledger throughout the conversation. Preserve every grilling question and answer, accepted and rejected option, rationale, constraint, assumption, open question, and user correction. Do not compress away details that may change requirements.
- Do not move to architecture recommendations or implementation until the user confirms the design tree is settled.

## 3. Review architecture and bottlenecks

- Apply `improve-codebase-architecture` after grilling. Follow its module/depth/seam vocabulary and inspect project glossary and relevant ADRs before recommending changes.
- Ground findings in repository evidence. For each candidate, record affected domain modules, current behavior, bottleneck or friction, evidence and confidence, likely scale impact, operational tradeoffs, and what measurement would verify it. Do not present unmeasured capacity as fact.
- Present the architecture candidates and obtain the user's choice before specifying one. Keep the chosen design and any rejected alternatives in the decision ledger.

## 4. Track the work in Linear

- Once grilling and architecture selection settle the scope, create one Linear parent/tracking issue in the configured project and team. Include the target, accepted scope, current stage, and the complete decision ledger. Keep it current at each gate and link the OpenSpec change and delivery evidence as they become available.
- After the proposal is approved, use `to-tickets` to turn the work into the smallest useful ticket set. Keep one issue when the work is one coherent slice; create child issues only for independently deliverable slices, with real blocking relations. Link them to the parent tracking issue.

## 5. OpenSpec lifecycle

- Run `openspec-propose`, then `openspec-apply`, sync the approved changes to `main`, and run `openspec-archive` in that order. If `openspec/` exists, it is the single source of truth; do not create a competing spec. Follow the local OpenSpec format.
- Carry the complete decision ledger into the proposal. Include all requirements, workload assumptions, constraints, edge cases, operational expectations, rejected alternatives that explain scope, unknowns, and evidence references. Keep implementation paths/code out of the user-facing spec unless the local template requires them.
- Review the proposal against the ledger item by item. Mark unresolved questions explicitly; never silently convert assumptions into requirements. Ask the user to confirm the seams and proposal before applying changes.
- During `openspec-apply`, use Ponytail ultra: make the smallest complete implementation, preserve validation/error handling/accessibility and existing behavior, and check all callers and affected tests/fixtures/config. Do not add or run tests unless asked, consistent with the active project instructions.
- Verify only what the user authorized. Report commands run and results; distinguish checked facts from unverified claims.
- Sync the approved changes to `main` only when the user has authorized that delivery action and repository rules allow it. Preserve history, inspect the exact branch and diff, and do not discard unrelated work.
- Run `openspec-archive` only after the implementation is synced and the change is complete. Verify the proposal moved to the archive and update the Linear parent and child issues to reflect the delivered state.
- If repo instructions or access settings prohibit a stage, stop at that boundary, preserve the prepared work, and state exactly which authorization or access is needed. Never bypass a restriction.

## Completion record

Report the actual stage reached (grilled, Linear tracking issue created, proposal drafted/approved, ticketed, applied, synced to main, archived). Link the Linear issue, tickets, and proposal. Include checks performed, unresolved assumptions, and any stage that could not run. Do not claim completion for a stage without verifying it.
