# Production API

The FastAPI service runs the generator with ONNX Runtime. It batches up to eight
segments on a single inference thread, with CUDA on supported hosts and CPU
inference for local development. The browser uploads and downloads audio directly
through Azure Blob Storage SAS URLs.

## Prepare the model and run locally

From the repository root, export the [trained generator checkpoint][checkpoint].
Git LFS checkouts have it under `packages/model/checkpoints/best`.

```sh
uv sync --locked --package audioreconstruction-onnx --extra export
uv run --no-sync python -m audioreconstruction_onnx.export \
  --checkpoint packages/model/checkpoints/best \
  --output packages/gcp/model-assets

uv sync --locked --package audioreconstruction-gcp
uv run --no-sync uvicorn gcp.app:app --reload
```

The export verifies batches of 1, 3, and 8 against PyTorch. The API expects a
variable batch dimension and the fixed channel count and segment length in
`config.json`. The workspace uses the CPU ONNX Runtime distribution. The GPU
image uses the separate `onnxruntime-gpu` distribution in `requirements.txt`.

Set `AZURE_STORAGE_ACCOUNT`, `AZURE_STORAGE_KEY`, `AZURE_UPLOAD_CONTAINER`, and
`AZURE_OUTPUT_CONTAINER` for uploads. `AZURE_BLOB_ENDPOINT` can point to Azurite.
`ALLOWED_ORIGINS` takes a comma-separated list and defaults to
`https://audioreconstruction.vercel.app`. Allow the same browser origin to send
`PUT` and `GET` to the Azure storage account. Set `MODEL_PATH` and optionally
`CONFIG_PATH` to override the local artifacts, or allow the service to load the
config next to the model.

## Build the GPU image

```sh
docker build --platform linux/amd64 -t "$IMAGE_URI" packages/gcp
```

Set `IMAGE_URI` to a versioned Artifact Registry image URI. The Docker build
copies the two files from `packages/gcp/model-assets` into the CUDA/cuDNN image.
The service listens on `PORT` and returns HTTP 503 from `/health-check` until
model initialization and warmup succeed.

## Deploy to Cloud Run

Choose an L4-supported `REGION` near the Azure storage account. Set `PROJECT_ID`
to the Cloud Run project and `SERVICE_ACCOUNT` to the runtime service account email.
Enable Cloud Run, Artifact Registry, and Secret Manager in that project. Create
the Artifact Registry repository in the image URI and give the runtime service
account Secret Manager access to the Azure secrets referenced below. Set
`AZURE_SECRET_VERSION` to the numeric version of each Azure secret to deploy.
Authenticate Docker to Artifact Registry before publishing.

```sh
docker push "$IMAGE_URI"

gcloud run deploy audioreconstruction-api \
  --project="$PROJECT_ID" \
  --region="$REGION" \
  --image="$IMAGE_URI" \
  --service-account="$SERVICE_ACCOUNT" \
  --allow-unauthenticated \
  --execution-environment=gen2 \
  --gpu=1 \
  --gpu-type=nvidia-l4 \
  --no-gpu-zonal-redundancy \
  --cpu=4 \
  --memory=16Gi \
  --min=0 \
  --max=2 \
  --concurrency=16 \
  --timeout=300 \
  --no-cpu-throttling \
  --cpu-boost \
  --port=8080 \
  --startup-probe='httpGet.path=/health-check,httpGet.port=8080,timeoutSeconds=5,periodSeconds=10,failureThreshold=18' \
  --set-env-vars='^|^REQUIRE_CUDA=1|ALLOWED_ORIGINS=https://audioreconstruction.vercel.app' \
  --set-secrets="AZURE_STORAGE_ACCOUNT=azure-storage-account:${AZURE_SECRET_VERSION},AZURE_STORAGE_KEY=azure-storage-key:${AZURE_SECRET_VERSION},AZURE_UPLOAD_CONTAINER=azure-upload-container:${AZURE_SECRET_VERSION},AZURE_OUTPUT_CONTAINER=azure-output-container:${AZURE_SECRET_VERSION}"
```

`REQUIRE_CUDA=1` makes the Cloud Run startup probe fail if the service cannot
initialize the CUDA provider. The startup log identifies the active providers.
After checking `/health-check` and completing an Azure SAS upload and FLAC
download against the Cloud Run URL, set Vercel's `VITE_BACKEND_URL` to that URL
and redeploy the frontend.

### Billing budget

Create a project-scoped budget on the credit's billing account. Set
`CREDIT_START` and `CREDIT_END` to the credit window's dates in `YYYY-MM-DD`
format. Exclude credits from the calculation so the alerts track consumption
even while credits cover the charges. Billing alerts send notifications and
the Cloud Run service limit caps the number of instances.

```sh
gcloud billing budgets create \
  --billing-account="$BILLING_ACCOUNT_ID" \
  --display-name="Audio Reconstruction Cloud Run credit" \
  --budget-amount=300USD \
  --filter-projects="projects/${PROJECT_ID}" \
  --credit-types-treatment=exclude-all-credits \
  --start-date="$CREDIT_START" \
  --end-date="$CREDIT_END" \
  --threshold-rule=percent=0.50 \
  --threshold-rule=percent=0.80 \
  --threshold-rule=percent=0.95
```

The retained Modal entrypoint uses the same exported artifacts and GPU
requirements. Deploy it with
`uv run --locked --package audioreconstruction-gcp --extra modal modal deploy packages/gcp/modal_app.py`.

[checkpoint]: https://huggingface.co/rohanprasen-kedari/audioreconstruction/tree/main/checkpoints/best
