# JobPilot — Stop Only JobPilot-Managed Processes on Windows
$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $RootDir ".jobpilot-pids.json"

if (Test-Path $PidFile) {
    $data = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($pidVal in @($data.backend_pid, $data.frontend_pid)) {
        if ($pidVal) {
            Write-Host "Stopping JobPilot process tree PID $pidVal ..."
            & taskkill.exe /PID $pidVal /T /F | Out-Null
        }
    }
    Remove-Item $PidFile -Force
}

# Stop only JobPilot-tracked managed browser PIDs (never touches user's personal Chrome!)
$ManagedDir = Join-Path $RootDir "backend\browser_profiles\.managed_pids"
if (Test-Path $ManagedDir) {
    Get-ChildItem $ManagedDir -Filter "*.json" | ForEach-Object {
        try {
            $b = Get-Content $_.FullName -Raw | ConvertFrom-Json
            if ($b.pid) {
                Write-Host "Stopping JobPilot browser PID $($b.pid) ($($b.portal_code)) ..."
                & taskkill.exe /PID $b.pid /T /F | Out-Null
            }
            Remove-Item $_.FullName -Force
        } catch {}
    }
}

Write-Host "JobPilot stopped cleanly." -ForegroundColor Green
