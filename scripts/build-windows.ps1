param(
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

$WindowsDist = Join-Path $Root "dist\windows"
$PackageDir = Join-Path $WindowsDist "ScreenshotTranslator"
$BuildRoot = Join-Path $Root "build\pyinstaller"
$SpecDir = Join-Path $BuildRoot "spec"
$WorkRoot = Join-Path $BuildRoot "work"
$RelativePackageDir = "dist\windows\ScreenshotTranslator"

function Assert-ChildPath {
    param(
        [string]$Parent,
        [string]$Child
    )

    $ParentPath = [System.IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    $ChildPath = [System.IO.Path]::GetFullPath($Child).TrimEnd('\') + '\'
    if (-not $ChildPath.StartsWith($ParentPath, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to clean a path outside the expected output folder: $Child"
    }
}

function Write-PackagedLauncher {
    param([string]$Path)

    $Launcher = @'
param(
    [string]$BackendHost = "127.0.0.1",
    [int]$BackendPort = 8000
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$PackageRoot = $PSScriptRoot
$BackendExe = Join-Path $PackageRoot "ScreenshotTranslatorBackend.exe"
$ClientExe = Join-Path $PackageRoot "ScreenshotTranslator.exe"
$LocalConfig = Join-Path $PackageRoot "scripts\server.local.ps1"
$BackendUrl = "http://{0}:{1}" -f $BackendHost, $BackendPort

function Test-TcpPortOpen {
    param(
        [string]$HostName,
        [int]$Port
    )

    $Client = New-Object System.Net.Sockets.TcpClient
    try {
        $Connection = $Client.BeginConnect($HostName, $Port, $null, $null)
        $Connected = $Connection.AsyncWaitHandle.WaitOne(500, $false)
        if (-not $Connected) {
            return $false
        }

        $Client.EndConnect($Connection)
        return $true
    }
    catch {
        return $false
    }
    finally {
        $Client.Close()
    }
}

if (Test-Path $LocalConfig) {
    . $LocalConfig
    Write-Host "Loaded local server config."
}

if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
    Write-Host ("Backend is already running: {0}" -f $BackendUrl)
}
else {
    Write-Host ("Starting backend: {0}" -f $BackendUrl)
    $BackendArguments = @(
        "--host",
        $BackendHost,
        "--port",
        [string]$BackendPort
    )
    Start-Process -FilePath $BackendExe -ArgumentList $BackendArguments -WindowStyle Hidden -WorkingDirectory $PackageRoot

    $Deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $Deadline) {
        if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
            Write-Host ("Backend is ready: {0}" -f $BackendUrl)
            break
        }

        Start-Sleep -Milliseconds 500
    }
}

Write-Host "Starting client."
Start-Process -FilePath $ClientExe -WorkingDirectory $PackageRoot
'@

    Set-Content -Path $Path -Value $Launcher -Encoding UTF8
}

function Invoke-PyInstaller {
    param(
        [string]$Name,
        [string]$Entry,
        [switch]$Windowed,
        [string[]]$HiddenImports = @()
    )

    $Mode = if ($Windowed) { "--windowed" } else { "--console" }
    $Arguments = @(
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        $Mode,
        "--name",
        $Name,
        "--paths",
        $Root,
        "--distpath",
        $PackageDir,
        "--workpath",
        (Join-Path $WorkRoot $Name),
        "--specpath",
        $SpecDir
    )

    foreach ($ImportName in $HiddenImports) {
        $Arguments += @("--hidden-import", $ImportName)
    }

    $Arguments += $Entry
    & $Python @Arguments
}

if ($DryRun) {
    Write-Host "DryRun: would build ScreenshotTranslator.exe"
    Write-Host "DryRun: would build ScreenshotTranslatorBackend.exe"
    Write-Host "DryRun: would write start-packaged.ps1"
    Write-Host ("DryRun: package directory {0}" -f $RelativePackageDir)
    return
}

New-Item -ItemType Directory -Force -Path $WindowsDist | Out-Null
Assert-ChildPath -Parent $WindowsDist -Child $PackageDir
if (Test-Path $PackageDir) {
    Remove-Item -LiteralPath $PackageDir -Recurse -Force
}

New-Item -ItemType Directory -Force -Path $PackageDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $PackageDir "scripts") | Out-Null

Invoke-PyInstaller `
    -Name "ScreenshotTranslator" `
    -Entry "client\app\main.py" `
    -Windowed `
    -HiddenImports @(
        "pynput.keyboard._win32",
        "pynput._util.win32"
    )

Invoke-PyInstaller `
    -Name "ScreenshotTranslatorBackend" `
    -Entry "server\app\main.py" `
    -HiddenImports @(
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on"
    )

Write-PackagedLauncher -Path (Join-Path $PackageDir "start-packaged.ps1")

Write-Host ("Built package: {0}" -f $RelativePackageDir)
Write-Host "Use start-packaged.ps1 to launch the backend and client together."
