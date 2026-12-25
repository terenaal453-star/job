#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== JobPilot Diagnostics ==="
echo "Python: $(python3 --version)"
echo "Node:   $(node --version)"
echo "Docker: $(docker --version 2>/dev/null || echo 'not installed')"
cd "$ROOT_DIR/backend"
if [ -x ".venv/bin/python" ]; then
  .venv/bin/python manage.py check
  .venv/bin/python -c "import playwright, pdfplumber, docx, openpyxl; print('Core Python libs OK')"
  .venv/bin/python -c "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(headless=True); b.close(); p.stop(); print('Playwright Chromium launch OK')"
else
  echo "ERROR: backend/.venv not found. Run scripts/setup.sh first."
fi
