# Deploy the Cloud Run API

This guide covers the backend in `packages/gcp`. It runs a public CPU API, a private NVIDIA L4 worker, Firestore, Cloud Tasks, and Cloud Scheduler on Google Cloud. Audio files use Azure Blob Storage. The future frontend is `apps/web-next`.

The implementation and this procedure have not yet been verified against a live Cloud Run L4 deployment. Keep admission closed until the setup and verification steps below are complete.

## 1. Choose the environments

Use a Clerk development instance for local development or staging and a separate Clerk production instance for production. Each API deployment accepts tokens from **one Clerk issuer**, configured by `CLERK_ISSUER`. Deploy separate API environments when you need to use both instances at the same time.

Record these values for each environment:

| Value | Where to find it | Where it is used |
| --- | --- | --- |
| Clerk publishable key | Clerk Dashboard → select the instance → **API keys**. Development starts with `pk_test_`; production starts with `pk_live_`. | The future `apps/web-next` frontend and its hosting environment. |
| Clerk issuer URL | Clerk Dashboard → select the same instance → **API keys** and find the Frontend API or JWKS endpoint. Use the issuer URL corresponding to that instance, without `/.well-known/jwks.json`. Confirm it matches the `iss` claim in a development session token. | `CLERK_ISSUER` on the CPU API. |
| Clerk secret key | Clerk Dashboard → **API keys**. Development starts with `sk_test_`; production starts with `sk_live_`. | The current backend verifies session tokens using public JWKS and does not use this key. Keep it in a secret manager if a future server-side Clerk integration needs it. |
| Frontend origin | The full origin of the frontend, including scheme and port when applicable. | `ALLOWED_ORIGINS` on the CPU API and the Azure Blob Storage CORS rule. |

Do not paste secret keys into this guide, Git, a `VITE_` or `NEXT_PUBLIC_` variable, or a chat. Clerk production setup requires configuring its production domain and DNS in the Clerk Dashboard. Development users are separate from production users. See [Clerk production deployment](https://clerk.com/docs/guides/development/deployment/production) and [session-token verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification).

### Where to put the keys

The frontend has not been implemented. When adding Clerk to `apps/web-next`, place the publishable key in that frontend's local environment file and configure the production publishable key in its hosting provider's production environment. Follow the Clerk Next.js integration documentation at that time to select the variable names.

For this backend, configure the matching issuer URL and allowed frontend origin on the **CPU Cloud Run service**. The service verifies Clerk signatures with `CLERK_ISSUER/.well-known/jwks.json` and validates the issuer and authorized origin. No Clerk publishable or secret key is read by the current Python code.

For local backend runs, copy `packages/gcp/.env.example` to `packages/gcp/.env` and edit the values:

```sh
cp packages/gcp/.env.example packages/gcp/.env
uv run --no-sync uvicorn gcp.app:app --port 8000
```

The app and worker load this file automatically. Use the actual local frontend port. The worker can be started similarly on port 8001. Store the guest signing key and Azure credentials only in the ignored local `.env` file or the shell environment. Guest sessions and quotas also require a running Firestore emulator or a Firestore database in the ADC-selected Google Cloud project.

## 2. Prepare the Google Cloud project

1. Select a billing-enabled project dedicated to this Cloud Run stack and choose a region that supports Cloud Run L4. Keep development and production configuration separate and include all project costs in your budget.
2. Enable Cloud Run, Artifact Registry, Secret Manager, Firestore, Cloud Tasks, Cloud Scheduler, Cloud Quotas, and the service-account/IAM APIs needed to create the identities. Enable billing budget alerts for the project.
3. Create a Firestore **Native mode, Standard edition** database. The code uses the `(default)` database unless `FIRESTORE_DATABASE` is set. Select its location deliberately. Configure TTL on the `rates` collection group's `expiresAt` field.
4. Create a regional Docker repository in Artifact Registry for the API and worker images.
5. Create a Cloud Tasks queue named `reconstruction` in the same region. Set a maximum of 16 concurrent dispatches, 20 attempts, a 1,800-second retry duration, 10-second minimum backoff, and 120-second maximum backoff.
6. Create four service accounts for the CPU API runtime, GPU worker runtime, Cloud Tasks invocation, and Scheduler invocation. Grant the runtimes Firestore access and the relevant Secret Manager access. Grant the API runtime permission to enqueue tasks and to use the task invoker identity. Grant the task invoker `roles/run.invoker` on the GPU worker after deployment. Configure the Scheduler service agent and the person creating the job so Scheduler can mint an OIDC token for the Scheduler invoker. Grant the deployment identity permission to deploy services and use their runtime service accounts.

Cloud Tasks targets the private worker with an OIDC token. Scheduler targets the public CPU service's maintenance endpoint with an OIDC token that the application verifies against `MAINTENANCE_AUDIENCE` and `MAINTENANCE_INVOKER`. Keep these identities distinct. The CPU API is public because guest and Clerk authentication are handled by the application. [Cloud Tasks authentication](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks) · [Cloud Scheduler authentication](https://docs.cloud.google.com/scheduler/docs/http-target-auth)

## 3. Configure the L4 ceiling

Use one L4-capable region and restrict deployment permissions so other services, jobs, worker pools, and regions cannot bypass the intended ceiling. The worker deploy script requires the effective **non-zonal L4 allocation quota to be exactly three** for the chosen project and region. It exits if it cannot verify that value. The script also sets the worker maximum to three and the minimum to zero.

Google states that a first L4 service deployment can automatically grant three non-zonal GPUs. The script checks quota **before** deployment, so a new project whose quota remains zero will need its quota resolved before the script can proceed. Do not bypass this check. Cloud Run's maximum-instance setting alone can briefly be exceeded. [Cloud Run GPU quotas](https://docs.cloud.google.com/run/quotas) · [Cloud Run maximum instances](https://docs.cloud.google.com/run/docs/configuring/max-instances-limits)

## 4. Prepare Azure and secrets

Create or select Azure upload and output containers for this Cloud Run deployment. Configure Blob Storage CORS to permit the frontend origin to upload with `PUT` and the `x-ms-blob-type` header, and to download with `GET`. Configure lifecycle cleanup as a fallback for abandoned objects. Verify that your chosen retention settings support the API's 24-hour result availability.

Create these Google Secret Manager secrets and add the corresponding values:

| Secret name | Value |
| --- | --- |
| `azure-storage-account` | Azure storage account name |
| `azure-storage-key` | Azure storage account key |
| `azure-upload-container` | Upload container name |
| `azure-output-container` | Output container name |
| `guest-signing-key` | A long, randomly generated signing secret |

The CPU API needs all five secrets. The worker needs the four Azure secrets. The provided deployment commands use the `latest` secret version. Grant access to each runtime account. The existing local Azure `.env` does not automatically populate Google Secret Manager.

## 5. Build and deploy the services

Export the ONNX model and build and push the CPU and GPU images. The exact commands and deployment flags are in the [Cloud Run setup section](README.md#cloud-run-setup) of the package README. Set the project, region, image URIs, service accounts, Clerk issuer, frontend origin, and Scheduler audience before running those commands.

Deploy in this order:

1. Export the model into `packages/gcp/model-assets`, then build and push both images.
2. Run `packages/gcp/deploy-worker.sh`. Resolve quota or permissions errors before proceeding.
3. Obtain the worker's Cloud Run URL and grant the task invoker access to that worker.
4. Deploy the CPU API with `CLERK_ISSUER`, `ALLOWED_ORIGINS`, `TASK_QUEUE`, `WORKER_URL`, `TASK_INVOKER`, `MAINTENANCE_AUDIENCE`, and `MAINTENANCE_INVOKER`. Configure its five secret references. `TASK_QUEUE` is the full queue resource path.
5. Create a Cloud Scheduler HTTP job to `POST` to the CPU API's `/internal/maintenance` endpoint every minute. Configure its OIDC service account and audience to match `MAINTENANCE_INVOKER` and `MAINTENANCE_AUDIENCE`. Confirm Scheduler can mint the token and that the endpoint returns success.

The maintenance job reconciles missed dispatches and cleans up uploads and expired results. Verify it before accepting work.

## 6. Set the budget and admission control

The target is **US$275 gross across 90 days** for the new stack. Account for GPU instance time, CPU service, Firestore, Cloud Tasks, Scheduler, Artifact Registry, Secret Manager, logs, Azure storage and transfers, and retries. A Google Cloud budget alert does not cap spending, and direct Azure uploads can incur charges outside Google Cloud. [Cloud Billing budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets)

Admission is closed when `control/admission` is absent or disabled. In Firestore, create the document at collection `control`, document ID `admission` with these fields:

| Field | Firestore type | Meaning |
| --- | --- | --- |
| `enabled` | Boolean | Whether new work can be accepted. Start with `false`. |
| `endsAt` | Timestamp | End of the budget window in UTC. |
| `remainingMicrousd` | Integer | Amount available for job reservations, in millionths of a US dollar. |
| `jobReserveMicrousd` | Integer | Conservative reserve deducted for each accepted submission. |

One US dollar equals 1,000,000 microunits. The API requires enough time before `endsAt` for the configured queue and retry windows. The reservation is deducted at acceptance and is not replenished automatically. Preserve existing queue counters and remaining balance when editing the document. The initial budget values must come from your actual project costs and a conservative workload estimate. Keep admission disabled until those values and a reserve for ongoing fixed costs are established.

Set Google Cloud billing alerts and review both Google Cloud and Azure spend regularly. The in-app reservation is an estimate, so it cannot guarantee a hard invoice ceiling.

## 7. Verify before enabling traffic

- Check the CPU API's `/health-check` and OpenAPI documentation at `/docs`. Confirm the GPU worker startup probe succeeds and logs identify the CUDA provider.
- Verify Scheduler delivery and Cloud Tasks authentication, and confirm the worker cannot be invoked publicly.
- Check Azure CORS and a signed upload, reconstruction, and signed FLAC download using a test client. Exercise guest and Clerk tokens, including rejection of an invalid token and access to another owner's job.
- Verify concurrent Firestore reservations, quota reporting through `GET /api/v1/audio-quota`, duplicate requests, cancellation, worker retry, cleanup, and job recovery.
- Run an authorized L4 workload to measure cold start, queue wait, processing time, GPU utilization, instance scaling, and cost. Confirm the three-GPU allocation ceiling and evaluate the 80% utilization target under sustained load.
- Reconcile the budget reserve against measured costs before changing `control/admission.enabled` to `true`.

Frontend Clerk sign-in and integration with this API will be built in `apps/web-next` separately. The current backend implementation and deployment guide do not create that frontend.
