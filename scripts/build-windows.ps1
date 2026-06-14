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

$AppVersion = (& $Python -c "from shared.version import APP_VERSION; print(APP_VERSION)").Trim()
$ReleaseChannel = (& $Python -c "from shared.version import RELEASE_CHANNEL; print(RELEASE_CHANNEL)").Trim()
$WindowsDist = Join-Path $Root "dist\windows"
$PackageDir = Join-Path $WindowsDist "ScreenTrans"
$ClientRuntimeDir = Join-Path $PackageDir "app"
$BackendRuntimeDir = Join-Path $PackageDir "backend"
$BuildRoot = Join-Path $Root "build\pyinstaller"
$SpecDir = Join-Path $BuildRoot "spec"
$WorkRoot = Join-Path $BuildRoot "work"
$RelativePackageDir = "dist\windows\ScreenTrans"
$PortableDir = Join-Path $WindowsDist "ScreenTrans-portable"
$PortableZip = Join-Path $WindowsDist "ScreenTrans-portable.zip"
$PortableZipSha256 = Join-Path $WindowsDist "ScreenTrans-portable.zip.sha256"
$RelativePortableDir = "dist\windows\ScreenTrans-portable"
$RelativePortableZip = "dist\windows\ScreenTrans-portable.zip"
$RelativePortableZipSha256 = "dist\windows\ScreenTrans-portable.zip.sha256"
$ClientIcon = Join-Path $Root "client\app\assets\icons\screentrans.ico"
$ClientAssets = Join-Path $Root "client\app\assets"
$ClientAssetsData = "{0};client\app\assets" -f $ClientAssets
$ReadmeTemplate = Join-Path $Root "docs\windows-portable-readme.txt"
$TrialGuideTemplate = Join-Path $Root "docs\trial-guide.txt"
$ReleaseManifestName = "RELEASE-MANIFEST.json"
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
$BackendExe = Join-Path $PackageRoot "backend\ScreenTransBackend.exe"
$ClientExe = Join-Path $PackageRoot "app\ScreenTrans.exe"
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

function Get-OptionalEnvironmentValue {
    param([string[]]$Names)

    foreach ($Name in $Names) {
        $Value = [System.Environment]::GetEnvironmentVariable($Name, "Process")
        if (-not [string]::IsNullOrWhiteSpace($Value)) {
            return $Value.Trim()
        }
    }

    return ""
}

function Get-ExpectedProvider {
    $Provider = Get-OptionalEnvironmentValue -Names @(
        "TRANSLATION_PROVIDER",
        "SCREENSHOT_TRANSLATOR_PROVIDER"
    )
    if ([string]::IsNullOrWhiteSpace($Provider)) {
        return "mock"
    }

    return $Provider.Trim().ToLowerInvariant()
}

function Get-BackendHealth {
    try {
        return Invoke-RestMethod -Uri "$BackendUrl/health" -TimeoutSec 3
    }
    catch {
        return $null
    }
}

function Test-BackendMatchesLocalConfig {
    param([object]$Health)

    if ($null -eq $Health) {
        return $false
    }

    if ($Health.app -ne "ScreenTrans API") {
        return $false
    }

    $ExpectedProvider = Get-ExpectedProvider
    $RunningProvider = ([string]$Health.provider).Trim().ToLowerInvariant()
    if ($RunningProvider -ne $ExpectedProvider) {
        return $false
    }

    if ($ExpectedProvider -in @("openai_compatible", "cpamc")) {
        $ExpectedBaseUrl = Get-OptionalEnvironmentValue -Names @(
            "OPENAI_COMPATIBLE_BASE_URL",
            "CPAMC_BASE_URL",
            "OPENAI_BASE_URL"
        )
        $ExpectedModel = Get-OptionalEnvironmentValue -Names @(
            "OPENAI_COMPATIBLE_MODEL",
            "CPAMC_MODEL",
            "OPENAI_MODEL"
        )
        $ExpectedTextModel = Get-OptionalEnvironmentValue -Names @(
            "OPENAI_COMPATIBLE_TEXT_MODEL",
            "CPAMC_TEXT_MODEL",
            "OPENAI_TEXT_MODEL"
        )
        $ExpectedTextTimeoutRaw = Get-OptionalEnvironmentValue -Names @(
            "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS"
        )
        $ExpectedTextRetryRaw = Get-OptionalEnvironmentValue -Names @(
            "OPENAI_COMPATIBLE_TEXT_RETRY"
        )
        if ([string]::IsNullOrWhiteSpace($ExpectedTextTimeoutRaw)) {
            $ExpectedTextTimeout = 30.0
        }
        else {
            try {
                $ExpectedTextTimeout = [double]$ExpectedTextTimeoutRaw
            }
            catch {
                $ExpectedTextTimeout = 30.0
            }
        }
        $ExpectedTextRetry = $ExpectedTextRetryRaw.Trim().ToLowerInvariant() -in @("1", "true", "yes", "on")
        if (([string]$Health.openai_compatible_base_url).Trim() -ne $ExpectedBaseUrl) {
            return $false
        }

        if (([string]$Health.openai_compatible_model).Trim() -ne $ExpectedModel) {
            return $false
        }

        if (([string]$Health.openai_compatible_text_model).Trim() -ne $ExpectedTextModel) {
            return $false
        }

        if ([math]::Abs(([double]$Health.openai_compatible_text_timeout_seconds) - $ExpectedTextTimeout) -gt 0.001) {
            return $false
        }

        if ([bool]$Health.openai_compatible_text_retry_enabled -ne $ExpectedTextRetry) {
            return $false
        }
    }

    return $true
}

function Get-BackendListenerProcessId {
    try {
        $Lines = & netstat -ano -p tcp 2>$null
    }
    catch {
        return $null
    }

    foreach ($Line in $Lines) {
        $Columns = $Line.Trim() -split "\s+"
        if ($Columns.Count -lt 5) {
            continue
        }

        if ($Columns[0] -ne "TCP") {
            continue
        }

        if ($Columns[3] -ne "LISTENING") {
            continue
        }

        $PortPattern = ":{0}$" -f [regex]::Escape([string]$BackendPort)
        if ($Columns[1] -notmatch $PortPattern) {
            continue
        }

        return [int]$Columns[4]
    }

    return $null
}

function Start-PackagedBackend {
    param([bool]$WaitForReady = $true)

    Write-Host ("Starting backend: {0}" -f $BackendUrl)
    $BackendArguments = @(
        "--host",
        $BackendHost,
        "--port",
        [string]$BackendPort
    )
    Start-Process -FilePath $BackendExe -ArgumentList $BackendArguments -WindowStyle Hidden -WorkingDirectory $PackageRoot

    if (-not $WaitForReady) {
        Write-Host "Backend is starting in the background."
        return
    }

    $Deadline = (Get-Date).AddSeconds(3)
    while ((Get-Date) -lt $Deadline) {
        if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
            Write-Host ("Backend is ready: {0}" -f $BackendUrl)
            return
        }

        Start-Sleep -Milliseconds 500
    }

    Write-Host "Backend startup timed out. The client will still start."
}

function Start-Client {
    Write-Host "Starting client."
    Start-Process -FilePath $ClientExe -WorkingDirectory $PackageRoot
}

function Restart-ExistingScreenTransBackend {
    param([object]$Health)

    if ($null -eq $Health -or $Health.app -ne "ScreenTrans API") {
        Write-Host "Port is open, but it is not a recognizable ScreenTrans backend. Keeping it unchanged."
        return $false
    }

    $ListenerProcessId = Get-BackendListenerProcessId
    if ($null -eq $ListenerProcessId) {
        Write-Host "Unable to find the backend process that owns the port. Please close the old backend and start again."
        return $false
    }

    Write-Host (
        "Backend config changed: running provider={0}, expected provider={1}. Restarting backend." -f `
        $Health.provider,
        (Get-ExpectedProvider)
    )
    Stop-Process -Id $ListenerProcessId -Force
    Start-Sleep -Milliseconds 800
    return $true
}

if (Test-Path $LocalConfig) {
    . $LocalConfig
    Write-Host "Loaded local server config."
}

Start-Client

if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
    $Health = Get-BackendHealth
    if (Test-BackendMatchesLocalConfig -Health $Health) {
        Write-Host ("Backend is already running: {0}" -f $BackendUrl)
    }
    elseif (Restart-ExistingScreenTransBackend -Health $Health) {
        Start-PackagedBackend -WaitForReady:$false
    }
    else {
        Write-Host "Existing backend was not restarted. The client will start, but translation may still use the old provider."
    }
}
else {
    Start-PackagedBackend -WaitForReady:$false
}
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
start "" "%~dp0ScreenTransLauncher.exe"
set "STARTUP_EXIT_CODE=0"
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

function Write-DiagnosticsScript {
    param([string]$Path)

    $Script = @'
param(
    [string]$BackendUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$PackageRoot = $PSScriptRoot
$ClientExe = Join-Path $PackageRoot "app\ScreenTrans.exe"
$BackendExe = Join-Path $PackageRoot "backend\ScreenTransBackend.exe"
$LauncherExe = Join-Path $PackageRoot "ScreenTransLauncher.exe"
$Launcher = Join-Path $PackageRoot "Start ScreenTrans.bat"
$Readme = Join-Path $PackageRoot "README.txt"
$TrialGuide = Join-Path $PackageRoot "TRIAL-GUIDE.txt"
$Manifest = Join-Path $PackageRoot "RELEASE-MANIFEST.json"
$LocalConfig = Join-Path $PackageRoot "scripts\server.local.ps1"
$Failed = $false

function Write-Check {
    param(
        [string]$Label,
        [bool]$Ok,
        [string]$Detail = ""
    )

    $Status = if ($Ok) { "OK" } else { "FAIL" }
    if (-not [string]::IsNullOrWhiteSpace($Detail)) {
        Write-Host ("[{0}] {1}: {2}" -f $Status, $Label, $Detail)
    }
    else {
        Write-Host ("[{0}] {1}" -f $Status, $Label)
    }

    if (-not $Ok) {
        $script:Failed = $true
    }
}

function Test-RequiredFile {
    param([string]$Path, [string]$Label)
    Write-Check -Label $Label -Ok (Test-Path $Path) -Detail $Path
}

Write-Host "ScreenTrans diagnostics"
Write-Host ("Package: {0}" -f $PackageRoot)

Test-RequiredFile -Path $ClientExe -Label "client executable"
Test-RequiredFile -Path $BackendExe -Label "backend executable"
Test-RequiredFile -Path $LauncherExe -Label "launcher executable"
Test-RequiredFile -Path $Launcher -Label "launcher"
Test-RequiredFile -Path $Readme -Label "README"
Test-RequiredFile -Path $TrialGuide -Label "trial guide"
Test-RequiredFile -Path $Manifest -Label "release manifest"

if (Test-Path $Manifest) {
    try {
        $ManifestPayload = Get-Content -Raw -Encoding UTF8 -Path $Manifest | ConvertFrom-Json
        Write-Check -Label "release version" -Ok (-not [string]::IsNullOrWhiteSpace([string]$ManifestPayload.version)) -Detail ([string]$ManifestPayload.version)
    }
    catch {
        Write-Check -Label "release manifest parse" -Ok $false -Detail $_.Exception.Message
    }
}

if (Test-Path $LocalConfig) {
    Write-Check -Label "local API config" -Ok $true -Detail $LocalConfig
}
else {
    Write-Host "[WARN] local API config is missing. Configure API in the app settings before real translation."
}

if (Test-Path $ClientExe) {
    $ClientProcess = Start-Process -FilePath $ClientExe -ArgumentList "--smoke-test" -NoNewWindow -Wait -PassThru
    Write-Check -Label "client smoke test" -Ok ($ClientProcess.ExitCode -eq 0) -Detail ("exit=" + $ClientProcess.ExitCode)
}

if (Test-Path $BackendExe) {
    $BackendProcess = Start-Process -FilePath $BackendExe -ArgumentList "--smoke-test" -NoNewWindow -Wait -PassThru
    Write-Check -Label "backend smoke test" -Ok ($BackendProcess.ExitCode -eq 0) -Detail ("exit=" + $BackendProcess.ExitCode)
}

try {
    $Health = Invoke-RestMethod -Uri "$BackendUrl/health" -TimeoutSec 3
    Write-Check -Label "running backend health" -Ok ($Health.app -eq "ScreenTrans API") -Detail ("provider=" + $Health.provider + "; version=" + $Health.version)
}
catch {
    Write-Host ("[WARN] running backend health unavailable: {0}" -f $_.Exception.Message)
    Write-Host "[INFO] Start ScreenTrans.bat will start the backend when it is not already running."
}

if ($Failed) {
    Write-Host "Diagnostics finished with failures."
    exit 1
}

Write-Host "Diagnostics finished without blocking failures."
exit 0
'@

    Set-Content -Path $Path -Value $Script -Encoding UTF8
}

function Write-DiagnosticsBatchLauncher {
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
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "& '.\diagnose.ps1'"
set "DIAG_EXIT_CODE=%ERRORLEVEL%"
popd
echo.
if "%DIAG_EXIT_CODE%"=="0" (
    echo Diagnostics completed.
) else (
    echo Diagnostics found a problem. See the messages above.
)
pause
exit /b %DIAG_EXIT_CODE%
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

function Write-TrialGuide {
    param([string]$Path)

    if (-not (Test-Path $TrialGuideTemplate)) {
        throw "Missing trial guide template: $TrialGuideTemplate"
    }

    Copy-Item -LiteralPath $TrialGuideTemplate -Destination $Path -Force
}

function New-ReleaseFileEntry {
    param(
        [string]$PackageRoot,
        [string]$RelativePath
    )

    $Path = Join-Path $PackageRoot $RelativePath
    $Item = Get-Item -LiteralPath $Path
    $Hash = Get-FileHash -LiteralPath $Path -Algorithm SHA256
    return [ordered]@{
        path = $RelativePath
        bytes = $Item.Length
        sha256 = $Hash.Hash.ToLowerInvariant()
    }
}

function Write-ReleaseManifest {
    param([string]$Path)

    $Manifest = [ordered]@{
        app = "ScreenTrans"
        version = $AppVersion
        channel = $ReleaseChannel
        built_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        package = "ScreenTrans-portable"
        files = @(
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "ScreenTransLauncher.exe"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "app\ScreenTrans.exe"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "backend\ScreenTransBackend.exe"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "Start ScreenTrans.bat"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "Run Diagnostics.bat"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "start-packaged.ps1"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "diagnose.ps1"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "README.txt"
            New-ReleaseFileEntry -PackageRoot $PackageDir -RelativePath "TRIAL-GUIDE.txt"
        )
        excludes = @(
            "scripts/server.local.ps1",
            "API keys",
            "screenshot images"
        )
    }

    $Manifest | ConvertTo-Json -Depth 5 | Set-Content -Path $Path -Encoding UTF8
}

function New-PortablePackage {
    Assert-ChildPath -Parent $WindowsDist -Child $PortableDir
    $ExistingLocalConfig = Read-ExistingPortableLocalConfig
    if (Test-Path $PortableDir) {
        Remove-Item -LiteralPath $PortableDir -Recurse -Force
    }

    if (Test-Path $PortableZip) {
        Remove-Item -LiteralPath $PortableZip -Force
    }

    if (Test-Path $PortableZipSha256) {
        Remove-Item -LiteralPath $PortableZipSha256 -Force
    }

    New-Item -ItemType Directory -Force -Path $PortableDir | Out-Null
    Copy-Item -Path (Join-Path $PackageDir "*") -Destination $PortableDir -Recurse -Force
    Compress-Archive -Path $PortableDir -DestinationPath $PortableZip -Force
    Restore-ExistingPortableLocalConfig -Content $ExistingLocalConfig
}

function Read-ExistingPortableLocalConfig {
    $Path = Join-Path $PortableDir "scripts\server.local.ps1"
    if (-not (Test-Path $Path)) {
        return $null
    }

    return Get-Content -Raw -Encoding UTF8 -LiteralPath $Path
}

function Restore-ExistingPortableLocalConfig {
    param([AllowNull()][string]$Content)

    if ([string]::IsNullOrEmpty($Content)) {
        return
    }

    $Path = Join-Path $PortableDir "scripts\server.local.ps1"
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    Set-Content -Path $Path -Value $Content -Encoding UTF8
    Write-Host "Restored existing local API config for this machine. It was not added to the portable zip."
}

function Write-PortableZipHash {
    $Hash = Get-FileHash -LiteralPath $PortableZip -Algorithm SHA256
    $Line = "{0}  {1}" -f $Hash.Hash.ToLowerInvariant(), (Split-Path -Leaf $PortableZip)
    Set-Content -Path $PortableZipSha256 -Value $Line -Encoding ASCII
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

function Move-OneDirBundle {
    param(
        [string]$Name,
        [string]$Destination
    )

    $BuiltDir = Join-Path $PackageDir $Name
    if (-not (Test-Path $BuiltDir)) {
        throw "Missing PyInstaller one-dir output for ${Name}: $BuiltDir"
    }

    if (Test-Path $Destination) {
        Remove-Item -LiteralPath $Destination -Recurse -Force
    }

    Move-Item -LiteralPath $BuiltDir -Destination $Destination -Force
}

function Invoke-PyInstaller {
    param(
        [string]$Name,
        [string]$Entry,
        [switch]$Windowed,
        [switch]$OneDir,
        [string]$Icon = "",
        [string[]]$AddData = @(),
        [string[]]$HiddenImports = @()
    )

    $Mode = if ($Windowed) { "--windowed" } else { "--console" }
    $BundleMode = if ($OneDir) { "--onedir" } else { "--onefile" }
    $Arguments = @(
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        $BundleMode,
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
    Write-Host "DryRun: would build ScreenTransLauncher.exe"
    Write-Host "DryRun: would write start-packaged.ps1"
    Write-Host "DryRun: would write Start ScreenTrans.bat"
    Write-Host "DryRun: would write diagnose.ps1"
    Write-Host "DryRun: would write Run Diagnostics.bat"
    Write-Host "DryRun: would write README.txt"
    Write-Host "DryRun: would write TRIAL-GUIDE.txt"
    Write-Host "DryRun: would write RELEASE-MANIFEST.json"
    Write-Host "DryRun: would create portable package directory"
    Write-Host "DryRun: would create portable zip"
    Write-Host "DryRun: would write portable zip SHA256"
    Write-Host "DryRun: would remove legacy ScreenshotTranslator artifacts"
    Write-Host ("DryRun: package directory {0}" -f $RelativePackageDir)
    Write-Host ("DryRun: portable package directory {0}" -f $RelativePortableDir)
    Write-Host ("DryRun: portable zip {0}" -f $RelativePortableZip)
    Write-Host ("DryRun: portable zip SHA256 {0}" -f $RelativePortableZipSha256)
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
    -OneDir `
    -Icon $ClientIcon `
    -AddData @(
        $ClientAssetsData
    ) `
    -HiddenImports @(
        "pynput.keyboard._win32",
        "pynput._util.win32"
    )
Move-OneDirBundle -Name "ScreenTrans" -Destination $ClientRuntimeDir

Invoke-PyInstaller `
    -Name "ScreenTransBackend" `
    -Entry "server\app\main.py" `
    -Windowed `
    -OneDir `
    -HiddenImports @(
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on"
    )
Move-OneDirBundle -Name "ScreenTransBackend" -Destination $BackendRuntimeDir

Invoke-PyInstaller `
    -Name "ScreenTransLauncher" `
    -Entry "client\app\packaged_launcher.py" `
    -Windowed `
    -Icon $ClientIcon

Write-PackagedLauncher -Path (Join-Path $PackageDir "start-packaged.ps1")
Write-BatchLauncher -Path (Join-Path $PackageDir "Start ScreenTrans.bat")
Write-DiagnosticsScript -Path (Join-Path $PackageDir "diagnose.ps1")
Write-DiagnosticsBatchLauncher -Path (Join-Path $PackageDir "Run Diagnostics.bat")
Write-ReleaseReadme -Path (Join-Path $PackageDir "README.txt")
Write-TrialGuide -Path (Join-Path $PackageDir "TRIAL-GUIDE.txt")
Write-ReleaseManifest -Path (Join-Path $PackageDir $ReleaseManifestName)
New-PortablePackage
Write-PortableZipHash

Write-Host ("Built package: {0}" -f $RelativePackageDir)
Write-Host ("Built portable package: {0}" -f $RelativePortableDir)
Write-Host ("Built portable zip: {0}" -f $RelativePortableZip)
Write-Host ("Built portable zip SHA256: {0}" -f $RelativePortableZipSha256)
Write-Host "Use ScreenTransLauncher.exe for normal startup. Start ScreenTrans.bat is kept as a fallback."
