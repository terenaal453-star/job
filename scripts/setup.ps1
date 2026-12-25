# JobPilot — Windows PowerShell Setup Script
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path "$RootDir\.env")) {
    Copy-Item "$RootDir\.env.example" "$RootDir\.env"
    Write-Host "Created .env from .env.example"
}

Write-Host "==> Setting up Python backend..."
Set-Location "$RootDir\backend"
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe manage.py migrate

Write-Host "==> Installing frontend dependencies..."
Set-Location "$RootDir\frontend"
npm install

Write-Host "==> Setup complete! Start backend with 'backend\.venv\Scripts\python.exe backend\manage.py runserver' and frontend with 'npm run dev' inside frontend\."
