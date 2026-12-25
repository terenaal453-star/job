#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "Starting JobPilot backend on http://127.0.0.1:8000 ..."
(cd "$ROOT_DIR/backend" && .venv/bin/python manage.py runserver 0.0.0.0:8000) &
BACK_PID=$!

echo "Starting JobPilot frontend on http://localhost:3000 ..."
(cd "$ROOT_DIR/frontend" && npm run dev) &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null || true" EXIT INT TERM
wait
