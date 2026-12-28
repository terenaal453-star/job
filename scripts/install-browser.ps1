# JobPilot — Install & Verify Playwright Chromium on Windows 10/11
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RootDir "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "ERROR: Virtual environment not found at $VenvPython" -ForegroundColor Red
    Write-Host "Run .\scripts\setup.ps1 first to create the Python virtual environment."
    exit 1
}

Write-Host "==> Installing Playwright Chromium using $VenvPython ..." -ForegroundColor Cyan
& $VenvPython -m playwright install chromium

Write-Host "==> Verifying cross-platform browser detection..." -ForegroundColor Cyan
$EnvCheck = @"
import os, sys, json
sys.path.insert(0, r'$RootDir\backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django; django.setup()
from apps.browser_automation.browser_manager import get_browser_environment
print(json.dumps(get_browser_environment(), indent=2))
"@
& $VenvPython -c $EnvCheck
Write-Host "==> Browser check complete." -ForegroundColor Green
