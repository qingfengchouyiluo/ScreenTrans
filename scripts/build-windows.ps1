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
$PackageDir = Join-Path $WindowsDist "ScreenTrans"
$BuildRoot = Join-Path $Root "build\pyinstaller"
$SpecDir = Join-Path $BuildRoot "spec"
$WorkRoot = Join-Path $BuildRoot "work"
$RelativePackageDir = "dist\windows\ScreenTrans"
$PortableDir = Join-Path $WindowsDist "ScreenTrans-portable"
$PortableZip = Join-Path $WindowsDist "ScreenTrans-portable.zip"
$RelativePortableDir = "dist\windows\ScreenTrans-portable"
$RelativePortableZip = "dist\windows\ScreenTrans-portable.zip"
$ClientIcon = Join-Path $Root "client\app\assets\icons\screentrans.ico"
$ClientAssets = Join-Path $Root "client\app\assets"
$ClientAssetsData = "{0};client\app\assets" -f $ClientAssets
$ReadmeTemplate = Join-Path $Root "docs\windows-portable-readme.txt"
$LegacyReleaseArtifacts = @(
    "ScreenshotTranslator",
    "ScreenshotTranslator-portable",
    "ScreenshotTranslator-portable.zip"
)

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
$BackendExe = Join-Path $PackageRoot "ScreenTransBackend.exe"
$ClientExe = Join-Path $PackageRoot "ScreenTrans.exe"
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

function Write-BatchLauncher {
    param([string]$Path)

    $Launcher = @'
@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 (
    echo Failed to enter package directory.
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "& '.\start-packaged.ps1'"
set "STARTUP_EXIT_CODE=%ERRORLEVEL%"
popd
if not "%STARTUP_EXIT_CODE%"=="0" (
    echo.
    echo Startup failed with exit code %STARTUP_EXIT_CODE%. See README.txt for troubleshooting.
    pause
    exit /b %STARTUP_EXIT_CODE%
)
'@

    Set-Content -Path $Path -Value $Launcher -Encoding ASCII
}

function Write-ReleaseReadme {
    param([string]$Path)

    if (-not (Test-Path $ReadmeTemplate)) {
        throw "Missing release README template: $ReadmeTemplate"
    }

    Copy-Item -LiteralPath $ReadmeTemplate -Destination $Path -Force
}

function New-PortablePackage {
    Assert-ChildPath -Parent $WindowsDist -Child $PortableDir
    if (Test-Path $PortableDir) {
        Remove-Item -LiteralPath $PortableDir -Recurse -Force
    }

    if (Test-Path $PortableZip) {
        Remove-Item -LiteralPath $PortableZip -Force
    }

    New-Item -ItemType Directory -Force -Path $PortableDir | Out-Null
    Copy-Item -Path (Join-Path $PackageDir "*") -Destination $PortableDir -Recurse -Force
    Compress-Archive -Path $PortableDir -DestinationPath $PortableZip -Force
}

function Remove-LegacyReleaseArtifacts {
    foreach ($ArtifactName in $LegacyReleaseArtifacts) {
        $ArtifactPath = Join-Path $WindowsDist $ArtifactName
        Assert-ChildPath -Parent $WindowsDist -Child $ArtifactPath
        if (-not (Test-Path $ArtifactPath)) {
            continue
        }

        Remove-Item -LiteralPath $ArtifactPath -Recurse -Force
    }
}

function Invoke-PyInstaller {
    param(
        [string]$Name,
        [string]$Entry,
        [switch]$Windowed,
        [string]$Icon = "",
        [string[]]$AddData = @(),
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

    foreach ($DataPath in $AddData) {
        $Arguments += @("--add-data", $DataPath)
    }

    if ($Icon) {
        $Arguments += @("--icon", $Icon)
    }

    $Arguments += $Entry
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed for $Name with exit code $LASTEXITCODE"
    }
}

if ($DryRun) {
    Write-Host "DryRun: would build ScreenTrans.exe"
    Write-Host "DryRun: would build ScreenTransBackend.exe"
    Write-Host "DryRun: would write start-packaged.ps1"
    Write-Host "DryRun: would write Start ScreenTrans.bat"
    Write-Host "DryRun: would write README.txt"
    Write-Host "DryRun: would create portable package directory"
    Write-Host "DryRun: would create portable zip"
    Write-Host "DryRun: would remove legacy ScreenshotTranslator artifacts"
    Write-Host ("DryRun: package directory {0}" -f $RelativePackageDir)
    Write-Host ("DryRun: portable package directory {0}" -f $RelativePortableDir)
    Write-Host ("DryRun: portable zip {0}" -f $RelativePortableZip)
    return
}

New-Item -ItemType Directory -Force -Path $WindowsDist | Out-Null
Remove-LegacyReleaseArtifacts
Assert-ChildPath -Parent $WindowsDist -Child $PackageDir
if (Test-Path $PackageDir) {
    Remove-Item -LiteralPath $PackageDir -Recurse -Force
}

New-Item -ItemType Directory -Force -Path $PackageDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $PackageDir "scripts") | Out-Null

Invoke-PyInstaller `
    -Name "ScreenTrans" `
    -Entry "client\app\main.py" `
    -Windowed `
    -Icon $ClientIcon `
    -AddData @(
        $ClientAssetsData
    ) `
    -HiddenImports @(
        "pynput.keyboard._win32",
        "pynput._util.win32"
    )

Invoke-PyInstaller `
    -Name "ScreenTransBackend" `
    -Entry "server\app\main.py" `
    -HiddenImports @(
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on"
    )

Write-PackagedLauncher -Path (Join-Path $PackageDir "start-packaged.ps1")
Write-BatchLauncher -Path (Join-Path $PackageDir "Start ScreenTrans.bat")
Write-ReleaseReadme -Path (Join-Path $PackageDir "README.txt")
New-PortablePackage

Write-Host ("Built package: {0}" -f $RelativePackageDir)
Write-Host ("Built portable package: {0}" -f $RelativePortableDir)
Write-Host ("Built portable zip: {0}" -f $RelativePortableZip)
Write-Host "Use Start ScreenTrans.bat for normal startup."
