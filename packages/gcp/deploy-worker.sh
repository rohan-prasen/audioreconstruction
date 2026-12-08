#!/usr/bin/env bash
set -euo pipefail

: "${PROJECT_ID:?Set the dedicated GCP project ID}"
: "${REGION:=asia-southeast1}"
: "${FIRESTORE_DATABASE:=audioreconstruction-db}"
: "${WORKER_IMAGE:?Set the versioned Artifact Registry worker image}"
: "${WORKER_ACCOUNT:?Set the worker runtime service account}"

quota_id=NvidiaL4GpuAllocNoZonalRedundancyPerProjectRegion
gcloud quotas info describe "$quota_id" --service=run.googleapis.com \
    --project="$PROJECT_ID" --format=json |
    jq -e --arg region "$REGION" '
        (.dimensionsInfos // .dimensionsInfo // [])
        | map(select((.dimensions.region == $region) or
          ((.applicableLocations // []) | index($region) != null)))
        | first | (.details.value // .details.quotaValue) | tonumber == 3
    ' >/dev/null || {
    echo "Unable to verify the effective regional non-zonal L4 quota of three. Deployment stopped." >&2
    exit 1
}

gcloud run deploy reconstruction-worker --project="$PROJECT_ID" --region="$REGION" \
    --image="$WORKER_IMAGE" --service-account="$WORKER_ACCOUNT" \
    --no-allow-unauthenticated --execution-environment=gen2 \
    --gpu=1 --gpu-type=nvidia-l4 --no-gpu-zonal-redundancy \
    --cpu=4 --memory=16Gi --min=0 --max=3 --concurrency=6 \
    --timeout=900 --no-cpu-throttling --cpu-boost \
    --startup-probe='httpGet.path=/health-check,httpGet.port=8080,timeoutSeconds=5,periodSeconds=10,failureThreshold=18' \
    --set-env-vars="REQUIRE_CUDA=1,FIRESTORE_DATABASE=$FIRESTORE_DATABASE" \
    --set-secrets='AZURE_STORAGE_ACCOUNT=azure-storage-account:latest,AZURE_STORAGE_KEY=azure-storage-key:latest,AZURE_UPLOAD_CONTAINER=azure-upload-container:latest,AZURE_OUTPUT_CONTAINER=azure-output-container:latest'
