## Why

Before the first deployment, limit anonymous consumption while keeping reconstruction available to guests and account holders through the same public interface. Make deployment approachable for the existing Singapore infrastructure.

## What Changes

- Reduce the guest allowance from 50 to 10 audio minutes per 24-hour window and add a shared 30-minute guest allowance per submission IP.
- Reserve and settle both guest allowances atomically while retaining account allowances and shared GPU processing.
- Document authentication, quota behavior and errors in Swagger; improve the GCP Console deployment guide and worker deployment script for the named Firestore database and Singapore resources.
- Keep the existing API version and protect the private worker, budget controls and three-GPU deployment preflight.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cloud-run-reconstruction`: Guest and shared-network allowance, quota visibility and deployment documentation.

## Impact

GCP identity, submission, Firestore transactions, worker settlement, tests, OpenAPI documentation, deployment script and guide. Azure and Clerk remain in use; frontend integration is separate. No live deployment or version bump is included.
