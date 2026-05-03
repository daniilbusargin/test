#!/usr/bin/env bash
# Deploy to a Yandex Cloud VM (simpler alternative to Serverless Containers).
# Run this locally; it SSHes into the VM and sets everything up.
#
# Usage:
#   VM_IP=<public IP>  SSH_KEY=~/.ssh/id_rsa  bash deploy/yc-vm.sh

set -euo pipefail

VM_IP="${VM_IP:?Set VM_IP}"
SSH_KEY="${SSH_KEY:-~/.ssh/id_rsa}"
REMOTE_DIR="/opt/voice-assistant"
REMOTE_USER="${REMOTE_USER:-ubuntu}"

echo "=== Syncing source to VM ==="
rsync -avz --exclude='.git' --exclude='audio_tmp' --exclude='logs' \
    -e "ssh -i ${SSH_KEY}" \
    ./ "${REMOTE_USER}@${VM_IP}:${REMOTE_DIR}/"

echo "=== Installing dependencies and restarting service on VM ==="
ssh -i "${SSH_KEY}" "${REMOTE_USER}@${VM_IP}" bash <<'ENDSSH'
set -euo pipefail
cd /opt/voice-assistant

# Install Docker if missing
if ! command -v docker &>/dev/null; then
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker $USER
fi

# Copy env file if not present
[ -f .env ] || cp .env.example .env
echo "⚠️  Edit /opt/voice-assistant/.env with real credentials if not done yet."

docker compose pull 2>/dev/null || true
docker compose up -d --build

echo "✅ Service running. Logs: docker compose logs -f"
ENDSSH

echo ""
echo "✅ Deployed to VM ${VM_IP}"
echo "   Health check: curl http://${VM_IP}:8000/health"
echo ""
echo "Next: point MTS Exolve webhooks to http://${VM_IP}:8000/webhook/call"
echo "      (use a domain + TLS in production)"
