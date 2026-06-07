$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$LocalConfig = Join-Path $PSScriptRoot "server.local.ps1"
if (Test-Path $LocalConfig) {
    . $LocalConfig
    Write-Host "Loaded local server config: $LocalConfig"
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

& $Python -m uvicorn server.app.main:app --host 127.0.0.1 --port 8000 --reload
