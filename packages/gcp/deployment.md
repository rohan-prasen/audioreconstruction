# Deploy the Cloud Run API

This guide covers the backend in `packages/gcp`. It runs a public CPU API, a private NVIDIA L4 worker, Firestore, Cloud Tasks, and Cloud Scheduler on Google Cloud. Audio files use Azure Blob Storage. The future frontend is `apps/app`.

The implementation and this procedure have not yet been verified against a live Cloud Run L4 deployment. Keep admission closed until the setup and verification steps below are complete.

## If you are new to Google Cloud

Google Cloud **projects** are containers for resources and billing. A project ID identifies the project in commands; it is not necessarily the project display name. **Artifact Registry** is the container image registry (similar to Azure Container Registry). **Cloud Run services** run those images. A Cloud Run **service account** is the identity the running container uses to access other resources. **Cloud Tasks** delivers queued jobs to the private worker, and **Cloud Scheduler** triggers maintenance. **Firestore** stores job and quota state; Azure Blob Storage continues to hold the audio files.

There are two images and two Cloud Run services behind one public API. The CPU service accepts both guest and signed-in requests. The GPU worker is private and processes jobs for both groups. This guide uses the Google Cloud Console for configuration and a terminal on your own computer to build and push the images and deploy the worker. It does not deploy the Next.js frontend.

Commands below are for macOS or Linux. Run them in the same terminal window, from the repository root, in the order shown. Variables such as `$PROJECT_ID` exist only in that terminal window; repeat the setup if you open a new one. Lines beginning with `#` are explanations, not commands. Commands that change cloud resources or push images are clearly identified before they appear.

For this staging setup use region `asia-southeast1` (Singapore), Firestore database `audioreconstruction-db`, Artifact Registry Docker repository `audioreconstruction`, and Cloud Tasks queue `reconstruction`. The Azure account is in Australia East. The frontend URL is `https://audioreconstruction.rohanprasenkedari.dev/app`; its browser origin is `https://audioreconstruction.rohanprasenkedari.dev` (without `/app`). Set this origin in both `ALLOWED_ORIGINS` and Azure CORS.

In the [Google Cloud Console](https://console.cloud.google.com/), select your staging project from the project selector. Under **Firestore → Databases**, verify the named database and region. Under **Artifact Registry → Repositories**, verify the Docker repository and region. Under **Cloud Tasks → Queues**, verify the queue and region. These resources already exist; do not create duplicates. Set `FIRESTORE_DATABASE=audioreconstruction-db` on **both** Cloud Run runtimes.

Guests do not need Clerk accounts: the frontend integration can create a guest session and retain its bearer token. Guests have 10 audio minutes per 24 hours, and guest jobs submitted from one IP share 30 minutes. Signed-in accounts have 100 minutes per 24 hours keyed to their canonical verified email (so deleting and recreating a Clerk account does not reset the allowance), and signed-in jobs from one IP share a separate 300-minute safety cap per 24 hours (configurable via `ACCOUNT_NETWORK_QUOTA_MS`). Shared networks can exhaust their common allowance; changing IP can bypass the IP abuse control. Both user types submit through the same public API and use the same private GPU worker.

## 1. Choose the environments

Use a Clerk development instance for local development or staging and a separate Clerk production instance for production. Each API deployment accepts tokens from **one Clerk issuer**, configured by `CLERK_ISSUER`. Deploy separate API environments when you need to use both instances at the same time.

Record these values for each environment:

| Value | Where to find it | Where it is used |
| --- | --- | --- |
| Clerk publishable key | Clerk Dashboard → select the instance → **API keys**. Development starts with `pk_test_`; production starts with `pk_live_`. | The future `apps/app` frontend and its hosting environment. |
| Clerk issuer URL | Clerk Dashboard → select the same instance → **API keys** and find the Frontend API or JWKS endpoint. Use the issuer URL corresponding to that instance, without `/.well-known/jwks.json`. Confirm it matches the `iss` claim in a development session token. | `CLERK_ISSUER` on the CPU API. |
| Clerk secret key | Clerk Dashboard → **API keys**. Development starts with `sk_test_`; production starts with `sk_live_`. | The current backend verifies session tokens using public JWKS and does not use this key. Keep it in a secret manager if a future server-side Clerk integration needs it. |
| Frontend origin | The full origin of the frontend, including scheme and port when applicable. | `ALLOWED_ORIGINS` on the CPU API and the Azure Blob Storage CORS rule. |

Do not paste secret keys into this guide, Git, a `VITE_` or `NEXT_PUBLIC_` variable, or a chat. Clerk production setup requires configuring its production domain and DNS in the Clerk Dashboard. Development users are separate from production users. See [Clerk production deployment](https://clerk.com/docs/guides/development/deployment/production) and [session-token verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification).

### Where to put the keys

The frontend has not been implemented. When adding Clerk to `apps/app`, place the publishable key in that frontend's local environment file and configure the production publishable key in its hosting provider's production environment. Follow the Clerk Next.js integration documentation at that time to select the variable names.

For this backend, configure the matching issuer URL and allowed frontend origin on the **CPU Cloud Run service**. In Clerk Dashboard → **Sessions → Customize session token**, include `"email": "{{user.primary_email_address}}"` and `"email_verified": "{{user.email_verified}}"` before deploying the API. The service verifies Clerk signatures with `CLERK_ISSUER/.well-known/jwks.json` and validates the issuer, authorized origin, and verified email claims. No Clerk publishable or secret key is read by the current Python code.

For local backend runs, copy `packages/gcp/.env.example` to `packages/gcp/.env` and edit the values:

```sh
cp packages/gcp/.env.example packages/gcp/.env
uv run --no-sync uvicorn gcp.app:app --port 8000
```

The app and worker load this file automatically. Use the actual local frontend port. The worker can be started similarly on port 8001. Store the guest signing key and Azure credentials only in the ignored local `.env` file or the shell environment. Guest sessions and quotas also require a running Firestore emulator or a Firestore database in the ADC-selected Google Cloud project.

## 2. Prepare the Google Cloud project

1. Select a billing-enabled project dedicated to this Cloud Run stack and choose a region that supports Cloud Run L4. Keep development and production configuration separate and include all project costs in your budget.
2. Enable Cloud Run, Artifact Registry, Secret Manager, Firestore, Cloud Tasks, Cloud Scheduler, Cloud Quotas, and the service-account/IAM APIs needed to create the identities. Enable billing budget alerts for the project.
3. Verify your existing Firestore **Native mode, Standard edition** database `audioreconstruction-db`. The code uses `(default)` unless `FIRESTORE_DATABASE` is set. In **Firestore → Time-to-live**, configure TTL on the `rates` collection group's `expiresAt` field.
4. Verify the existing regional Docker repository `audioreconstruction` in Artifact Registry.
5. In **Cloud Tasks → Queues**, open the existing `reconstruction` queue in `asia-southeast1` and edit its configuration. Set a maximum of 16 concurrent dispatches, 20 attempts, a 1,800-second retry duration, 10-second minimum backoff, and 120-second maximum backoff.
6. Create four service accounts for the CPU API runtime, GPU worker runtime, Cloud Tasks invocation, and Scheduler invocation. Grant the runtimes Firestore access and the relevant Secret Manager access. Grant the API runtime permission to enqueue tasks and to use the task invoker identity. Grant the task invoker `roles/run.invoker` on the GPU worker after deployment. Configure the Scheduler service agent and the person creating the job so Scheduler can mint an OIDC token for the Scheduler invoker. Grant the deployment identity permission to deploy services and use their runtime service accounts.

Cloud Tasks targets the private worker with an OIDC token. Scheduler targets the public CPU service's maintenance endpoint with an OIDC token that the application verifies against `MAINTENANCE_AUDIENCE` and `MAINTENANCE_INVOKER`. Keep these identities distinct. The CPU API is public because guest and Clerk authentication are handled by the application. [Cloud Tasks authentication](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks) · [Cloud Scheduler authentication](https://docs.cloud.google.com/scheduler/docs/http-target-auth)

In the Console, use **APIs & Services → Library** to enable the APIs listed above. Under **IAM & Admin → Service Accounts**, create the four identities and copy their email addresses; these are the runtime and invoker values used below. In **IAM & Admin → IAM**, grant each runtime **Cloud Datastore User** (`roles/datastore.user`) for Firestore access, and grant the CPU runtime **Cloud Tasks Enqueuer** (`roles/cloudtasks.enqueuer`). Under **IAM & Admin → Service Accounts**, open the task invoker, select **Permissions → Grant access**, and grant the CPU runtime **Service Account User** (`roles/iam.serviceAccountUser`) on that account. Under **Cloud Run → reconstruction-worker → Permissions**, grant **Cloud Run Invoker** (`roles/run.invoker`) to the task invoker after the worker exists. The person creating Scheduler's job also needs permission to use its invoker identity. Configure Scheduler's OIDC caller separately; do not make the worker public.

## 3. Configure the L4 ceiling

Use one L4-capable region and restrict deployment permissions so other services, jobs, worker pools, and regions cannot bypass the intended ceiling. The worker deploy script requires the effective **non-zonal L4 allocation quota to be exactly three** for the chosen project and region. It exits if it cannot verify that value. The script also sets the worker maximum to three and the minimum to zero.

Google states that a first L4 service deployment can automatically grant three non-zonal GPUs. The script checks quota **before** deployment, so a new project whose quota remains zero will need its quota resolved before the script can proceed. Do not bypass this check. Cloud Run's maximum-instance setting alone can briefly be exceeded. [Cloud Run GPU quotas](https://docs.cloud.google.com/run/quotas) · [Cloud Run maximum instances](https://docs.cloud.google.com/run/docs/configuring/max-instances-limits)

## 4. Prepare Azure and secrets

Create or select Azure upload and output containers for this Cloud Run deployment. Configure Blob Storage CORS to permit the frontend origin to upload with `PUT` and the `x-ms-blob-type` and `Content-Type` headers, and to download with `GET`. Configure lifecycle cleanup as a fallback for abandoned objects. Verify that your chosen retention settings support the API's 24-hour result availability.

Create these Google Secret Manager secrets and add the corresponding values:

| Secret name | Value |
| --- | --- |
| `azure-storage-account` | Azure storage account name |
| `azure-storage-key` | Azure storage account key |
| `azure-upload-container` | Upload container name |
| `azure-output-container` | Output container name |
| `guest-signing-key` | A long, randomly generated signing secret |

The CPU API needs all five secrets. The worker needs the four Azure secrets. The provided deployment commands use the `latest` secret version. Grant access to each runtime account. The existing local Azure `.env` does not automatically populate Google Secret Manager.

In **Security → Secret Manager**, open each existing secret, choose **Permissions → Grant access**, select the appropriate runtime service account and grant **Secret Manager Secret Accessor**. Grant the CPU identity access to all five; grant the worker identity access only to the four Azure secrets. Do not enter secret values into the deployment command or frontend settings.

## 5. Build and deploy the services

### 5.1. Check your local tools

On your computer, install [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), [Docker Desktop](https://docs.docker.com/desktop/), [uv](https://docs.astral.sh/uv/getting-started/installation/) and `jq`. Start Docker Desktop and wait for it to finish starting. Open a terminal in the repository root. Check the tools and Docker engine:

```sh
cd /Users/rohanprasenkedari/Projects/audioreconstruction
gcloud version
docker version
uv --version
jq --version
```

The `cd` path above is your current checkout; replace it if you use a different computer or clone. `docker version` must show both **Client** and **Server**. If the server section is missing, start Docker Desktop and retry. These commands do not deploy anything.

### 5.2. Select your Google Cloud project

In the Console's project selector, copy the **Project ID** of your staging project. Do not use the project number or display name. The first command opens a browser for Google sign-in; select an account that can push images and deploy Cloud Run services. Enter the project ID when prompted; the remaining commands configure this terminal and show what was selected:

```sh
gcloud auth login
printf 'Google Cloud project ID: '
read -r PROJECT_ID
export PROJECT_ID
export REGION=asia-southeast1
gcloud config set project "$PROJECT_ID"
gcloud config get-value project
```

Confirm the printed ID is your staging project before continuing. `gcloud auth login` authenticates your terminal; it does not expose a secret in this document. Setting the project changes the local gcloud default. If you use a different terminal later, repeat the variable setup.

### 5.3. Prepare the model

The GPU image needs the trained generator exported as ONNX **before the image is built**. From the repository root, check that your trained checkpoint has `generator.safetensors` and `config.json` in `packages/model/checkpoints/v1/best/`. If it is stored elsewhere, replace the checkpoint path in the export command with your actual path. The export runs on your computer; it does not train a model or require a GPU.

```sh
uv sync --locked --package audioreconstruction-onnx --extra export
ls -lh packages/model/checkpoints/v1/best/generator.safetensors packages/model/checkpoints/v1/best/config.json
uv run --no-sync python -m audioreconstruction_onnx.export \
  --checkpoint packages/model/checkpoints/v1/best \
  --output packages/gcp/model-assets
ls -lh packages/gcp/model-assets/model.onnx packages/gcp/model-assets/config.json
```

Stop if the checkpoint files or either exported file are missing, or if export verification fails. The model is bundled into the worker image; the CPU image does not load it. Do not put credentials in the build context.

### 5.4. Name, build and push both images

The following commands assign image names using your existing `audioreconstruction` Artifact Registry repository. The Git commit ID is used as the tag so that both images can be traced to the same source revision. Keep the terminal open; later commands reuse these values.

```sh
export IMAGE_TAG="$(git rev-parse --short=12 HEAD)"
export REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/audioreconstruction"
export WORKER_IMAGE="${REGISTRY}/reconstruction-worker:${IMAGE_TAG}"
export API_IMAGE="${REGISTRY}/reconstruction-api:${IMAGE_TAG}"
printf 'GPU image: %s\nCPU image: %s\n' "$WORKER_IMAGE" "$API_IMAGE"
```

Check that both printed paths contain the correct project ID and repository. Configure Docker to use your gcloud credentials for the Singapore registry; approve the Docker configuration prompt if shown:

```sh
gcloud auth configure-docker asia-southeast1-docker.pkg.dev
```

Build both Linux x86-64 images, even on an Apple Silicon Mac. Builds may take time and disk space. The second command uses the separate CPU Dockerfile; both use `packages/gcp` as the build context:

```sh
docker build --platform linux/amd64 -t "$WORKER_IMAGE" packages/gcp
docker build --platform linux/amd64 -f packages/gcp/Dockerfile.api -t "$API_IMAGE" packages/gcp
```

The next commands **upload the images** to your Artifact Registry repository and can incur storage and transfer costs:

```sh
docker push "$WORKER_IMAGE"
docker push "$API_IMAGE"
```

In **Artifact Registry → Repositories → audioreconstruction**, you should now see `reconstruction-worker` and `reconstruction-api` with the same tag. If pushing is denied, check the project selection and that your signed-in identity has Artifact Registry write access. See [Docker authentication](https://docs.cloud.google.com/artifact-registry/docs/docker/authentication) and [pushing images](https://docs.cloud.google.com/artifact-registry/docs/docker/pushing-and-pulling).

### 5.5. Deploy the private GPU worker

In **IAM & Admin → Service Accounts**, copy the email address of the worker runtime identity created in step 2. Enter that email below. The script checks the effective non-zonal L4 quota in Singapore, and **deploys the worker** only if it can verify the required quota of exactly three. It sets the named Firestore database, attaches the four Azure secrets, and keeps the worker private. Review [deploy-worker.sh](deploy-worker.sh) before running it.

```sh
printf 'Worker runtime service-account email: '
read -r WORKER_ACCOUNT
export WORKER_ACCOUNT
export FIRESTORE_DATABASE=audioreconstruction-db
packages/gcp/deploy-worker.sh
```

If the script cannot verify quota, stop and resolve the quota or permissions issue as described in section 3. Do not bypass the check. Once deployment succeeds, get the worker's stable URL:

```sh
export WORKER_URL="$(gcloud run services describe reconstruction-worker --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
printf 'Worker URL: %s\n' "$WORKER_URL"
```

In **Cloud Run → reconstruction-worker → Permissions**, grant **Cloud Run Invoker** to the Cloud Tasks invoker service account, not to all users. The worker runtime identity needs access to its four Azure secrets and Firestore. Test the startup probe and logs before proceeding.

### 5.6. Deploy the public CPU API

In **Cloud Run → Create service**, select the `reconstruction-api` image you pushed. Choose Singapore, allow unauthenticated invocation, and select the CPU runtime service account. This allows browsers to reach the API; protected endpoints still require a guest or Clerk bearer token. In **Container(s) → Variables & Secrets**, set the following environment variables. Use the service-account email addresses from step 2 and the worker URL printed above:

| Environment variable | Value |
| --- | --- |
| `FIRESTORE_DATABASE` | `audioreconstruction-db` |
| `ALLOWED_ORIGINS` | `https://audioreconstruction.rohanprasenkedari.dev` |
| `CLERK_ISSUER` | Your staging Clerk issuer URL, without `/.well-known/jwks.json` |
| `TASK_QUEUE` | `projects/PROJECT_ID/locations/asia-southeast1/queues/reconstruction`, replacing `PROJECT_ID` with your actual project ID |
| `WORKER_URL` | The printed worker URL, without a trailing endpoint path |
| `TASK_INVOKER` | Cloud Tasks invoker service-account email |
| `MAINTENANCE_INVOKER` | Scheduler invoker service-account email |
| `MAINTENANCE_AUDIENCE` | An audience URI you choose for maintenance; use the identical value in Scheduler. For example, `https://audioreconstruction.rohanprasenkedari.dev/internal/maintenance` |

Add these **secret references**, selecting the already-created Secret Manager secrets and a version. The script and sample command use `latest`; the CPU runtime identity must have access to each one:

| Container variable | Secret name |
| --- | --- |
| `GUEST_SIGNING_KEY` | `guest-signing-key` |
| `AZURE_STORAGE_ACCOUNT` | `azure-storage-account` |
| `AZURE_STORAGE_KEY` | `azure-storage-key` |
| `AZURE_UPLOAD_CONTAINER` | `azure-upload-container` |
| `AZURE_OUTPUT_CONTAINER` | `azure-output-container` |

Set minimum instances to 0, maximum instances to 2, one CPU, 512 MiB memory, concurrency 8 and request timeout 120 seconds. Create the service and copy its URL. Opening `CPU_API_URL/docs` displays Swagger. The `/health-check` only confirms the HTTP process is responding; it does not verify Firestore, Azure or the worker.

### 5.7. Set up maintenance

Open **Cloud Scheduler → Create job**. Select `asia-southeast1`, use frequency `* * * * *`, target HTTP, method POST and URL `CPU_API_URL/internal/maintenance`. Choose OIDC authentication and the Scheduler invoker service account; set the audience to exactly the `MAINTENANCE_AUDIENCE` configured on the CPU service. The maintenance job reconciles missed dispatches and cleans up uploads, results and expired network quota records. Verify a successful delivery before enabling admission.

Maintenance processes up to 64 records per category per invocation and stores scan positions in Firestore `maintenance_cursors` documents. A failed item is logged, unrelated work continues, and the request returns `503 maintenance_incomplete`; subsequent invocations advance through the scan and revisit failed items. Monitor failed Scheduler deliveries and CPU API maintenance warnings. The scan position does not change result expiry or extend download access.

To retrieve the CPU service URL and check its public health route from the same terminal:

```sh
export API_URL="$(gcloud run services describe reconstruction-api --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
printf 'CPU API URL: %s\nSwagger: %s/docs\n' "$API_URL" "$API_URL"
curl --fail --show-error "$API_URL/health-check"
```

If you chose a different CPU service name in the Console, replace `reconstruction-api` in the first command. A successful health response alone does not prove the cloud dependencies or GPU worker work.

In Azure Portal, open the storage account's **Resource sharing (CORS)** settings for Blob service and add the frontend origin, `PUT` and `GET`, and the `x-ms-blob-type` and `Content-Type` request headers. In Vercel, configure the Clerk publishable key for the intended environment when implementing the frontend, and use the CPU service URL as its backend URL. The backend uses the Clerk issuer URL, not the publishable or secret key.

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

Frontend Clerk sign-in and integration with this API will be built in `apps/app` separately. The current backend implementation and deployment guide do not create that frontend.
