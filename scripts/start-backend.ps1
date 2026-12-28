# JobPilot — Start Django Backend (Windows PowerShell)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "ERROR: Backend virtual environment missing at $VenvPython" -ForegroundColor Red
    Write-Host "Run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "==> Starting JobPilot Django backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Set-Location $BackendDir
& $VenvPython manage.py runserver 127.0.0.1:8000 --noreload
