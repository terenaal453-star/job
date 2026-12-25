#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "==> Setting up JobPilot in $ROOT_DIR"

if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  echo "Created .env from .env.example — remember to update DJANGO_SECRET_KEY for production."
fi

echo "==> Setting up Python backend virtualenv..."
cd "$ROOT_DIR/backend"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
.venv/bin/python manage.py migrate
.venv/bin/python manage.py check

echo "==> Installing frontend dependencies..."
cd "$ROOT_DIR/frontend"
npm install

echo "==> JobPilot setup complete! Run scripts/start.sh to launch backend and frontend."
