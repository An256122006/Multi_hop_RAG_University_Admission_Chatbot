#!/usr/bin/env bash
# ==============================================================================
# One-Command VPS Bootstrap & Zero-Downtime Deploy Script (Ubuntu 22.04 / 24.04)
# Usage:
#   chmod +x deploy/deploy.sh
#   ./deploy/deploy.sh
# ==============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-$(pwd)}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"

echo "==> [1/5] Checking Docker & Docker Compose..."
if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker Engine..."
  curl -fsSL https://get.docker.com | sh
  sudo usermod -aG docker "$USER" || true
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "ERROR: Docker Compose v2 plugin is required."
  exit 1
fi

echo "==> [2/5] Checking .env file..."
cd "$APP_DIR"
if [ ! -f ".env" ]; then
  cp .env.example .env
  SECRET=$(openssl rand -hex 32)
  sed -i "s|change-this-to-a-strong-32-byte-random-secret-key-for-fernet|${SECRET}|g" .env
  echo "WARNING: Created .env from .env.example with a fresh APP_SECRET_KEY."
  echo "         Please edit .env to set DOMAIN, ADMIN_TOKEN, and LLM API keys (or add keys in Admin UI)."
fi

echo "==> [3/5] Ensuring persistent data directories exist..."
mkdir -p data/raw data/processed data/uploads data/golden eval/results

echo "==> [4/5] Building & starting production containers..."
docker compose -f "$COMPOSE_FILE" pull phoenix caddy || true
docker compose -f "$COMPOSE_FILE" up -d --build --remove-orphans

echo "==> [5/5] Waiting for backend healthcheck..."
for i in $(seq 1 30); do
  if docker compose -f "$COMPOSE_FILE" exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" >/dev/null 2>&1; then
    echo "SUCCESS: PTIT Multi-hop RAG Chatbot is LIVE!"
    docker compose -f "$COMPOSE_FILE" ps
    exit 0
  fi
  echo "  waiting for backend... ($i/30)"
  sleep 3
done

echo "ERROR: Backend did not become healthy in time. Showing recent logs:"
docker compose -f "$COMPOSE_FILE" logs --tail=50 backend
exit 1
