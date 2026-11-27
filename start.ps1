<#
.SYNOPSIS
    Start AquaVision AI backend (FastAPI) and frontend (Vite) for local use.
#>
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"

$PythonExe = "python"
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
$BackendVenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (Test-Path $BackendVenvPython) {
    $PythonExe = $BackendVenvPython
} elseif (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
}

Write-Host "Starting AquaVision AI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath $PythonExe `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $BackendDir `
    -PassThru

try {
    Write-Host "Starting AquaVision AI Frontend on http://127.0.0.1:5173 ..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    npm run dev -- --host 127.0.0.1 --port 5173
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Write-Host "Stopping backend server (PID $($BackendProc.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
