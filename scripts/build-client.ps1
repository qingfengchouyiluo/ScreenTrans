$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

$ClientIcon = Join-Path $Root "client\app\assets\icons\screentrans.ico"
$ClientAssets = Join-Path $Root "client\app\assets"
$ClientAssetsData = "{0};client\app\assets" -f $ClientAssets

& $Python -m PyInstaller `
    --name ScreenTrans `
    --windowed `
    --onefile `
    --paths $Root `
    --icon $ClientIcon `
    --add-data $ClientAssetsData `
    client\app\main.py
