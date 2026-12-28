#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_URL="http://127.0.0.1:8000/api/v1/health/"

cleanup() {
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting JobPilot backend on http://127.0.0.1:8000 ..."
(
  cd "$ROOT_DIR/backend"
  exec .venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
) &
BACK_PID=$!

echo "Waiting for backend health check..."
READY=0
for _ in $(seq 1 60); do
  if ! kill -0 "$BACK_PID" 2>/dev/null; then
    echo "ERROR: Backend exited unexpectedly before becoming ready."
    exit 1
  fi
  if curl -fsS "$BACKEND_URL" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 0.5
done

if [ "$READY" -ne 1 ]; then
  echo "WARNING: Backend did not respond at $BACKEND_URL within 30s; continuing..."
else
  echo "Backend is ready."
fi

if [ "${DEV:-0}" = "1" ] || [ ! -f "$ROOT_DIR/frontend/.next/BUILD_ID" ]; then
  echo "Starting JobPilot frontend (dev mode) on http://localhost:3000 ..."
  (cd "$ROOT_DIR/frontend" && exec npm run dev) &
else
  echo "Starting JobPilot frontend (fast prebuilt mode) on http://localhost:3000 ..."
  (cd "$ROOT_DIR/frontend" && exec npm run start) &
fi
FRONT_PID=$!

wait
