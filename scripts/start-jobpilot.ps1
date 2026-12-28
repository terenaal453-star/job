# JobPilot — Start Backend + Frontend Together on Windows 10/11
param(
    [switch]$Dev
)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $RootDir ".jobpilot-pids.json"
$BackendScript = Join-Path $PSScriptRoot "start-backend.ps1"
$FrontendScript = Join-Path $PSScriptRoot "start-frontend.ps1"

$BackProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $BackendScript) -PassThru
Write-Host "Started backend window (PID $($BackProc.Id)). Waiting for http://127.0.0.1:8000/api/v1/health/ ..." -ForegroundColor Cyan

$Ready = $false
for ($i = 0; $i -lt 45; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/health/" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) { $Ready = $true; break }
    } catch {}
    Start-Sleep -Milliseconds 600
}
if ($Ready) {
    Write-Host "Backend is ready!" -ForegroundColor Green
} else {
    Write-Host "WARNING: Backend did not respond yet; check its terminal window for details." -ForegroundColor Yellow
}

$FrontArgs = @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $FrontendScript)
if ($Dev) { $FrontArgs += "-Dev" }
$FrontProc = Start-Process -FilePath "powershell.exe" -ArgumentList $FrontArgs -PassThru

@{
    backend_pid = $BackProc.Id
    frontend_pid = $FrontProc.Id
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

Write-Host "Started frontend window (PID $($FrontProc.Id))." -ForegroundColor Green
Write-Host "Open http://localhost:3000 when ready. Stop with .\scripts\stop-jobpilot.ps1" -ForegroundColor Cyan
