#!/usr/bin/env bash
# ==============================================================================
# Ultra-Lean Native Ubuntu EC2 Deploy Script (Optimized for t3.micro 1GB RAM / 8GB EBS)
# Runs: Caddy (Auto-HTTPS) + FastAPI Backend (Python 3.11 via uv) + Next.js Standalone
# Safe for both initial bootstrap and zero-bloat GitHub Actions CI/CD re-deploys.
# ==============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/eduguide}"
NODE_VERSION="22.14.0"

echo "==> [1/7] Ensuring 1.5GB swapfile on t3.micro..."
if ! swapon --show | grep -q "/swapfile"; then
  if [ ! -f /swapfile ]; then
    sudo fallocate -l 1536M /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile
  if ! grep -q "^/swapfile " /etc/fstab; then
    echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab >/dev/null
  fi
fi
free -h

echo "==> [2/7] Installing Caddy (Auto-HTTPS)..."
if ! command -v caddy >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y --no-install-recommends debian-keyring debian-archive-keyring apt-transport-https curl ca-certificates xz-utils
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y --no-install-recommends caddy
  sudo apt-get clean
  sudo rm -rf /var/lib/apt/lists/*
fi
caddy version

echo "==> [3/7] Installing uv & Python 3.11 runtime..."
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
uv python install 3.11

echo "==> [4/7] Installing Node.js ${NODE_VERSION} LTS..."
if ! command -v node >/dev/null 2>&1 || ! node -v | grep -q "^v22\."; then
  curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz" -o /tmp/node.tar.xz
  sudo tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1
  rm -f /tmp/node.tar.xz
fi
node -v && npm -v

echo "==> [5/7] Setting up Backend Python 3.11 venv (incremental by requirements hash)..."
cd "$APP_DIR"
mkdir -p data/raw data/processed data/uploads data/golden eval/results "$APP_DIR/.tmp"
if [ ! -d "$APP_DIR/.venv" ]; then
  uv venv --python 3.11 "$APP_DIR/.venv"
fi
REQ_HASH=$(sha256sum "$APP_DIR/backend/requirements.txt" | awk '{print $1}')
PREV_HASH=$(cat "$APP_DIR/.venv/.req_hash" 2>/dev/null || echo "")
if [ "$REQ_HASH" != "$PREV_HASH" ]; then
  TMPDIR="$APP_DIR/.tmp" uv pip install --python "$APP_DIR/.venv/bin/python" --no-cache -r "$APP_DIR/backend/requirements.txt"
  echo "$REQ_HASH" > "$APP_DIR/.venv/.req_hash"
else
  echo "  requirements.txt unchanged -> skipping pip install"
fi
rm -rf "$APP_DIR/.tmp"

echo "==> [6/7] Building Next.js Standalone Frontend & pruning build cache..."
# Temporarily free RAM on t3.micro during Next.js compilation
sudo systemctl stop eduguide-frontend 2>/dev/null || true
cd "$APP_DIR/frontend"
rm -rf .next
NEXT_PUBLIC_API_URL="" NODE_OPTIONS="--max-old-space-size=1024" npm ci --no-audit --no-fund
NEXT_PUBLIC_API_URL="" NEXT_TELEMETRY_DISABLED=1 NODE_OPTIONS="--max-old-space-size=1024" npm run build
cp -r .next/static .next/standalone/.next/static
if [ -d public ]; then
  cp -r public .next/standalone/public
fi
# Free ~350MB disk on 8GB EBS (standalone server bundles its own minimal node_modules)
rm -rf node_modules .next/cache "$HOME/.npm"

echo "==> [7/7] Configuring systemd services & Caddy Auto-HTTPS..."
sudo tee /etc/systemd/system/eduguide-backend.service >/dev/null <<EOF
[Unit]
Description=PTIT EduGuide Multi-hop RAG FastAPI Backend
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=${APP_DIR}/backend
EnvironmentFile=${APP_DIR}/.env
Environment=PYTHONPATH=${APP_DIR}/backend
Environment=PYTHONUNBUFFERED=1
ExecStart=${APP_DIR}/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/eduguide-frontend.service >/dev/null <<EOF
[Unit]
Description=PTIT EduGuide Next.js Standalone Frontend
After=network-online.target eduguide-backend.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=${APP_DIR}/frontend/.next/standalone
Environment=NODE_ENV=production
Environment=PORT=3000
Environment=HOSTNAME=127.0.0.1
Environment=NEXT_TELEMETRY_DISABLED=1
ExecStart=/usr/local/bin/node ${APP_DIR}/frontend/.next/standalone/server.js
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo cp "$APP_DIR/deploy/Caddyfile.ec2" /etc/caddy/Caddyfile
sudo caddy validate --config /etc/caddy/Caddyfile

sudo systemctl daemon-reload
sudo systemctl enable eduguide-backend eduguide-frontend caddy
sudo systemctl restart eduguide-backend
sudo systemctl restart eduguide-frontend
sudo systemctl reload caddy || sudo systemctl restart caddy

echo "==> Waiting for Backend & Frontend healthchecks..."
for i in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "Backend /health:"
    curl -fsS http://127.0.0.1:8000/health
    echo ""
    break
  fi
  echo "  waiting for backend ($i/40)..."
  sleep 3
done

curl -fsSI http://127.0.0.1:3000/ | head -n 5
echo "==> Disk & Memory after deploy:"
df -h /
free -h
echo "SUCCESS: EduGuide deployed cleanly!"
