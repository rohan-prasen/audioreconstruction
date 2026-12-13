## Why

Separate personal and network quota reads can produce a mixed-time allowance, and a missing client IP currently hides the network limit.

## What Changes

- Read both quota records in one Firestore transaction.
- Return a temporary error if the network identity or either quota record cannot be read.
- Preserve the existing quota response and admission rules.

## Capabilities

### Modified Capabilities

- `cloud-run-reconstruction`: Read the caller's effective allowance consistently.

## Impact

The GCP quota endpoint, Firestore read path, and their tests and documentation.
