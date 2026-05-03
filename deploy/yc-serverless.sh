#!/usr/bin/env bash
# Deploy to Yandex Cloud Serverless Containers.
# Prerequisites:
#   yc CLI installed and authenticated: https://cloud.yandex.ru/docs/cli/
#   Docker logged in to Yandex Container Registry:
#     docker login --username iam --password $(yc iam create-token) cr.yandex
#
# Usage:
#   export FOLDER_ID=b1g...
#   export REGISTRY_ID=crp...      # yc container registry list
#   export CONTAINER_NAME=voice-assistant
#   bash deploy/yc-serverless.sh

set -euo pipefail

FOLDER_ID="${FOLDER_ID:?Set FOLDER_ID}"
REGISTRY_ID="${REGISTRY_ID:?Set REGISTRY_ID}"
CONTAINER_NAME="${CONTAINER_NAME:-voice-assistant}"
IMAGE="cr.yandex/${REGISTRY_ID}/${CONTAINER_NAME}:latest"

echo "=== Building Docker image ==="
docker build -t "${IMAGE}" .

echo "=== Pushing to Yandex Container Registry ==="
docker push "${IMAGE}"

echo "=== Creating/updating Serverless Container ==="
# Check if container exists
if yc serverless container get --name "${CONTAINER_NAME}" --folder-id "${FOLDER_ID}" &>/dev/null; then
    CONTAINER_ID=$(yc serverless container get \
        --name "${CONTAINER_NAME}" \
        --folder-id "${FOLDER_ID}" \
        --format json | jq -r '.id')
    echo "Container exists: ${CONTAINER_ID}"
else
    CONTAINER_ID=$(yc serverless container create \
        --name "${CONTAINER_NAME}" \
        --folder-id "${FOLDER_ID}" \
        --format json | jq -r '.id')
    echo "Container created: ${CONTAINER_ID}"
fi

echo "=== Deploying new revision ==="
yc serverless container revision deploy \
    --container-id "${CONTAINER_ID}" \
    --image "${IMAGE}" \
    --cores 1 \
    --memory 512MB \
    --concurrency 8 \
    --execution-timeout 30s \
    --environment "$(paste -sd, deploy/env-vars.txt)" \
    --folder-id "${FOLDER_ID}"

echo "=== Making container public ==="
yc serverless container allow-unauthenticated-invoke \
    --id "${CONTAINER_ID}" \
    --folder-id "${FOLDER_ID}"

PUBLIC_URL=$(yc serverless container get \
    --id "${CONTAINER_ID}" \
    --folder-id "${FOLDER_ID}" \
    --format json | jq -r '.url')

echo ""
echo "✅ Deployed! Public URL: ${PUBLIC_URL}"
echo ""
echo "Configure this URL in MTS Exolve cabinet as the webhook base."
echo "  Incoming call webhook:  ${PUBLIC_URL}/webhook/call"
echo "  Hangup webhook:         ${PUBLIC_URL}/webhook/hangup"
