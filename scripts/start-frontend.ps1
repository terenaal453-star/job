# JobPilot — Start Next.js Frontend (Windows PowerShell)
param(
    [switch]$Dev
)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $RootDir "frontend"

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "ERROR: frontend\node_modules missing. Run 'npm.cmd install' inside frontend\." -ForegroundColor Red
    exit 1
}

Set-Location $FrontendDir
$BuildId = Join-Path $FrontendDir ".next\BUILD_ID"
if ($Dev -or -not (Test-Path $BuildId)) {
    Write-Host "==> Starting JobPilot frontend (dev mode) on http://localhost:3000 ..." -ForegroundColor Cyan
    & npm.cmd run dev
} else {
    Write-Host "==> Starting JobPilot frontend (fast prebuilt mode) on http://localhost:3000 ..." -ForegroundColor Cyan
    & npm.cmd run start
}
