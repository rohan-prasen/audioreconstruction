# Cloud Run reconstruction

The CPU API accepts browser uploads to Azure and stores owned jobs and audio allowances in Firestore. Cloud Tasks invokes the private Cloud Run L4 worker. The worker scales to zero and starts only for reconstruction traffic. The original Modal API is independently hosted from [packages/api](../api/README.md).

## Prepare the model and run locally

From the repository root:

```sh
uv sync --locked --package audioreconstruction-onnx --extra export
uv run --no-sync python -m audioreconstruction_onnx.export \
  --checkpoint packages/model/checkpoints/v1/best --output packages/gcp/model-assets
uv sync --locked --package audioreconstruction-gcp
cp packages/gcp/.env.example packages/gcp/.env
# Edit packages/gcp/.env with your local values, then:
uv run --no-sync uvicorn gcp.app:app --port 8000
uv run --no-sync uvicorn gcp.worker:app --port 8001
```

The API and worker load `packages/gcp/.env` automatically. For guest sessions and quotas, configure Firestore ADC for an existing database or run the Firestore emulator and set its host in `.env`. Also set a long random `GUEST_SIGNING_KEY`; `CLERK_ISSUER` is only needed for Clerk bearer tokens. Azure credentials are needed for signed upload/download URLs. Full reconstruction needs Firestore admission configuration, a Cloud Tasks queue, and a reachable worker. The local worker uses ONNX Runtime on CPU unless CUDA is available. The worker image ships its own CUDA runtime and model, and readiness requires successful warmup.

## Cloud Run setup

Use one dedicated GCP project and one L4 region. Restrict deployment IAM to the approved location and non-zonally-redundant worker. Do not run other GPU services, jobs, or worker pools in this project. Verify these restrictions independently of the regional allocation preflight. The worker deployment script checks the effective non-zonal L4 allocation for the chosen region and exits unless it is exactly three. This blocks launch where the default quota is still zero, where the quota cannot be read, or where it is larger. Resolve that condition with Google Cloud before deploying. The service maximum alone can briefly be exceeded.

Enable Cloud Run, Artifact Registry, Secret Manager, Firestore (Native/Standard), Cloud Tasks, Cloud Scheduler, and Cloud Quotas. Use distinct identities for the API and worker, a task invoker with `roles/run.invoker` on the worker, and a scheduler invoker. Grant the API and worker the minimum Firestore access they need, grant the API Cloud Tasks enqueue permission and permission to use the task invoker identity, and grant both runtimes access to their own Azure secrets. Grant the CPU runtime access to the secret `guest-signing-key`. Confirm Azure CORS allows PUT and GET from the staged origin. Use dedicated Azure containers to isolate cleanup from Modal. Set an Azure lifecycle fallback on those containers for orphaned blobs after the public retention window.

```sh
docker build --platform linux/amd64 -t "$WORKER_IMAGE" packages/gcp
docker build --platform linux/amd64 -f packages/gcp/Dockerfile.api -t "$API_IMAGE" packages/gcp
docker push "$WORKER_IMAGE"
docker push "$API_IMAGE"

packages/gcp/deploy-worker.sh

# Configure the existing reconstruction queue as described in deployment.md.

gcloud run deploy reconstruction-api --project="$PROJECT_ID" --region="$REGION" \
  --image="$API_IMAGE" --service-account="$API_ACCOUNT" --allow-unauthenticated \
  --min=0 --max=2 --cpu=1 --memory=512Mi --concurrency=8 --timeout=120 \
  --set-env-vars="^|^FIRESTORE_DATABASE=audioreconstruction-db|ALLOWED_ORIGINS=$BROWSER_ORIGIN|CLERK_ISSUER=$CLERK_ISSUER|TASK_QUEUE=$TASK_QUEUE|WORKER_URL=$WORKER_URL|TASK_INVOKER=$TASK_INVOKER|MAINTENANCE_AUDIENCE=$MAINTENANCE_AUDIENCE|MAINTENANCE_INVOKER=$MAINTENANCE_INVOKER" \
  --set-secrets='GUEST_SIGNING_KEY=guest-signing-key:latest,AZURE_STORAGE_ACCOUNT=azure-storage-account:latest,AZURE_STORAGE_KEY=azure-storage-key:latest,AZURE_UPLOAD_CONTAINER=azure-upload-container:latest,AZURE_OUTPUT_CONTAINER=azure-output-container:latest'
```

Set `TASK_QUEUE` to the full queue resource path and `WORKER_URL` to the worker's stable HTTPS URL after its deployment. Set `MAINTENANCE_AUDIENCE` to an agreed unique audience for this project and service. Create an authenticated Cloud Scheduler HTTP POST to `$API_URL/internal/maintenance` every minute with this audience and `$MAINTENANCE_INVOKER`. Verify its delivery before enabling admission. Configure Firestore TTL on `rates.expiresAt`. Use direct Cloud Run ingress for the public API and verify the trusted final forwarding hop with a spoofed-header check before enabling guests. If adding a proxy, verify and update the trust model first.

## Spend and throughput gates

Admission defaults to closed. In Firestore, create `control/admission` with `enabled` (boolean), `endsAt` (timestamp), `remainingMicrousd` and `jobReserveMicrousd` (integers). Preserve the counters and remaining balance when updating any control. Only enable admission after checking project spend to date and reserving enough margin for CPU, Firestore, Cloud Tasks, Scheduler, Azure storage and bandwidth, logging, and shutdown. Deduct that envelope from the US$275 gross 90-day budget before loading the job balance. The job reservation is charged at acceptance and is not recycled. Include cold starts, billable idle time, failure retries, and each file's cross-cloud traffic in the worst-case estimate. Set a budget alert and reconcile billing, including costs that continue after admissions close. Pause by setting `enabled` to false.

The 30-minute queue expiry, 14-minute worker lease and HTTP concurrency are staging defaults. Benchmark a cold start plus a 16-owner burst with waiting work and both guest and member MP3 sizes. Record model startup, first file start, completion latency, L4 utilization, Azure transfer, and cost per completed audio minute. Verify the 80% sustained utilization target, tune queue settings, and verify scale-in and allocated capacity before cutover. Provider alerts and SAS upload authorizations do not guarantee an invoice maximum on their own.

## API and future web client

### Authentication

Create a guest with `POST /api/v1/guest-sessions` and retain its returned `token`, or obtain a session token from Clerk after sign-in. Send that token on each protected request in the HTTP header `Authorization: Bearer <token>`. Tokens do not belong in request bodies or URLs. Guest tokens identify the quota owner; keep the same token to continue using that guest's quota and jobs.

In `/docs`, click **Authorize** and paste only the token, without `Bearer`. Swagger adds the header to protected requests. The health and guest-session routes are public. The private maintenance endpoint instead requires the Scheduler service account's Google OIDC token; the worker is protected by Cloud Run IAM. Missing or invalid credentials return `401` with `WWW-Authenticate: Bearer`; an unverified Clerk email returns `403` (`email_unverified`); an unavailable Clerk key service returns `503`. A successful health check does not verify Firestore, Azure, or Clerk connectivity.

Visit the CPU API's `/docs` for its versioned resource contract. `GET /api/v1/audio-quota` accepts the current guest or Clerk bearer credential and returns `limitMs`, `usedMs`, `reservedMs`, `remainingMs`, `resetAt`, `effectiveRemainingMs`, `limitedBy`, and `networkResetAt`. A queued reservation is immediately visible. Before the first reconstruction, the reset timestamp is null.

The future application frontend is `apps/app`. Its Clerk sign-in and API integration will be implemented separately. The backend verifies Clerk session tokens using `CLERK_ISSUER` and `ALLOWED_ORIGINS`; it obtains public signing keys from the issuer's JWKS endpoint and requires custom session token claims `email` and `email_verified` (configured in Clerk Dashboard → Sessions → Customize session token) so account quotas persist across account deletion and recreation. The backend does not require a Clerk secret key. The future frontend can obtain upload URLs, upload directly to Azure, submit owned upload IDs with an idempotency key, and follow the returned job.

For local API development, copy `packages/gcp/.env.example` to `packages/gcp/.env`; the API and worker load it automatically. Keep `.env` out of Git. For Cloud Run, configure the issuer and allowed origins as service environment variables and the guest signing key and Azure credentials in Secret Manager.
