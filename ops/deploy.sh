#!/bin/bash
# MatchIQ: One-command deploy to production VPS
# Usage: ./ops/deploy.sh [user@host]
set -euo pipefail

REMOTE="${1:-root@vexp.me}"
APP_DIR="/opt/eap-sports"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo "[INFO] Deploying MatchIQ to $REMOTE..."

# ─── 1. Sync project files ───────────────────────────────
echo "[INFO] Syncing files..."
rsync -azP --delete \
    --exclude='.venv' --exclude='node_modules' --exclude='__pycache__' \
    --exclude='.git' --exclude='*.pyc' --exclude='.skills' \
    --exclude='backups' --exclude='eap_sports.db' \
    "$PROJECT_DIR/" "$REMOTE:$APP_DIR/"

# ─── 2. Remote setup ─────────────────────────────────────
echo "[INFO] Running remote setup..."
ssh "$REMOTE" bash <<'EOF'
set -euo pipefail
APP_DIR="/opt/eap-sports"
cd "$APP_DIR"

# Python venv
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt

# Init DB schema
.venv/bin/python -c "from core.database import init_db; init_db()"

# Build Astro site
if [ -d web ]; then
    cd web && npm install --silent && npm run build && cd ..
fi

# Install systemd units
cp ops/eap-api.service /etc/systemd/system/
systemctl daemon-reload

# Install nginx config
cp ops/nginx.conf /etc/nginx/sites-available/eap-sports
ln -sf /etc/nginx/sites-available/eap-sports /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# Make scripts executable
chmod +x ops/backup.sh ops/watchdog.sh 2>/dev/null || true

# Start/restart API service
systemctl enable --now eap-api
systemctl restart eap-api

echo "[SUCCESS] Deploy complete!"
EOF

echo ""
echo "[INFO] MatchIQ is live at https://vexp.me"
echo "   API: https://vexp.me/api/health"
