param(
    [string]$PackageRoot = '',
    [string]$ZipPath = '',
    [switch]$DryRun,
    [switch]$SkipExeSmoke
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot
$ForbiddenApiKeyName = 'OPENAI_COMPATIBLE_' + 'API_KEY'
$ForbiddenKeyPrefix = 's' + 'k-'
if ([string]::IsNullOrWhiteSpace($PackageRoot)) {
    $PackageRoot = Join-Path $Root 'dist\windows\ScreenTrans-portable'
}
if ([string]::IsNullOrWhiteSpace($ZipPath)) {
    $ZipPath = Join-Path $Root 'dist\windows\ScreenTrans-portable.zip'
}
$ZipHashPath = $ZipPath + '.sha256'

function Assert-Exists {
    param([string]$Path, [string]$Label)
    if (-not (Test-Path $Path)) {
        throw ('Missing ' + $Label + ': ' + $Path)
    }
}

function Assert-NotExists {
    param([string]$Path, [string]$Label)
    if (Test-Path $Path) {
        throw ('Unexpected ' + $Label + ': ' + $Path)
    }
}

function Assert-TextContains {
    param([string]$Text, [string]$Expected, [string]$Label)
    if (-not $Text.Contains($Expected)) {
        throw ($Label + ' is missing expected text: ' + $Expected)
    }
}

function Assert-TextDoesNotContain {
    param([string]$Text, [string]$Unexpected, [string]$Label)
    if ($Text.Contains($Unexpected)) {
        throw ($Label + ' contains forbidden text: ' + $Unexpected)
    }
}

function Invoke-ExecutableSmokeTest {
    param([string]$FilePath, [string]$Label)
    $Process = Start-Process -FilePath $FilePath -ArgumentList '--smoke-test' -NoNewWindow -Wait -PassThru
    if ($Process.ExitCode -ne 0) {
        throw ($Label + ' smoke test failed with exit code ' + $Process.ExitCode)
    }
}

function Assert-ZipContains {
    param([string[]]$Entries, [string]$LeafName)
    $Match = $Entries | Where-Object { $_.Replace('\', '/').EndsWith('/' + $LeafName) -or $_ -eq $LeafName }
    if ($null -eq $Match) {
        throw ('Portable zip is missing expected entry: ' + $LeafName)
    }
}

function Assert-ZipDoesNotContain {
    param([string[]]$Entries, [string]$LeafName)
    $Match = $Entries | Where-Object { $_.Replace('\', '/').EndsWith('/' + $LeafName) -or $_ -eq $LeafName }
    if ($null -ne $Match) {
        throw ('Portable zip contains forbidden entry: ' + $LeafName)
    }
}

if ($DryRun) {
    Write-Host 'DryRun: would verify portable release package'
    Write-Host ('DryRun: package root ' + $PackageRoot)
    Write-Host ('DryRun: portable zip ' + $ZipPath)
    Write-Host 'DryRun: would check launchers, README, trial guide, secret exclusions, and executable smoke tests'
    return
}

$ClientRuntimeDir = Join-Path $PackageRoot 'app'
$BackendRuntimeDir = Join-Path $PackageRoot 'backend'
$ClientExe = Join-Path $ClientRuntimeDir 'ScreenTrans.exe'
$BackendExe = Join-Path $BackendRuntimeDir 'ScreenTransBackend.exe'
$LauncherExe = Join-Path $PackageRoot 'ScreenTransLauncher.exe'
$BatchLauncher = Join-Path $PackageRoot 'Start ScreenTrans.bat'
$DiagnosticsBatchLauncher = Join-Path $PackageRoot 'Run Diagnostics.bat'
$PowerShellLauncher = Join-Path $PackageRoot 'start-packaged.ps1'
$DiagnosticsScript = Join-Path $PackageRoot 'diagnose.ps1'
$Readme = Join-Path $PackageRoot 'README.txt'
$TrialGuide = Join-Path $PackageRoot 'TRIAL-GUIDE.txt'
$ReleaseManifest = Join-Path $PackageRoot 'RELEASE-MANIFEST.json'
$LocalConfig = Join-Path $PackageRoot 'scripts\server.local.ps1'

Assert-Exists -Path $PackageRoot -Label 'portable package directory'
Assert-Exists -Path $ClientRuntimeDir -Label 'client runtime directory'
Assert-Exists -Path $BackendRuntimeDir -Label 'backend runtime directory'
Assert-Exists -Path $ClientExe -Label 'client executable'
Assert-Exists -Path $BackendExe -Label 'backend executable'
Assert-Exists -Path $LauncherExe -Label 'launcher executable'
Assert-Exists -Path $BatchLauncher -Label 'batch launcher'
Assert-Exists -Path $DiagnosticsBatchLauncher -Label 'diagnostics batch launcher'
Assert-Exists -Path $PowerShellLauncher -Label 'PowerShell launcher'
Assert-Exists -Path $DiagnosticsScript -Label 'diagnostics script'
Assert-Exists -Path $Readme -Label 'README'
Assert-Exists -Path $TrialGuide -Label 'trial guide'
Assert-Exists -Path $ReleaseManifest -Label 'release manifest'
Assert-Exists -Path $ZipPath -Label 'portable zip'
Assert-Exists -Path $ZipHashPath -Label 'portable zip SHA256'
if (Test-Path $LocalConfig) {
    Write-Host ('[WARN] local API config exists in this machine package folder: ' + $LocalConfig)
    Write-Host '[INFO] The portable zip is still checked below and must not contain server.local.ps1.'
}

$ZipItem = Get-Item -LiteralPath $ZipPath
if ($ZipItem.Length -le 0) {
    throw ('Portable zip is empty: ' + $ZipPath)
}

$ExpectedZipHashLine = (Get-Content -Raw -Encoding ASCII -Path $ZipHashPath).Trim()
$ActualZipHash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
Assert-TextContains -Text $ExpectedZipHashLine -Expected $ActualZipHash -Label 'portable zip SHA256'

Add-Type -AssemblyName System.IO.Compression.FileSystem
$ZipArchive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
try {
    $ZipEntries = @($ZipArchive.Entries | ForEach-Object { $_.FullName })
}
finally {
    $ZipArchive.Dispose()
}
Assert-ZipContains -Entries $ZipEntries -LeafName 'ScreenTrans.exe'
Assert-ZipContains -Entries $ZipEntries -LeafName 'ScreenTransBackend.exe'
Assert-ZipContains -Entries $ZipEntries -LeafName 'ScreenTransLauncher.exe'
Assert-ZipContains -Entries $ZipEntries -LeafName 'Start ScreenTrans.bat'
Assert-ZipContains -Entries $ZipEntries -LeafName 'Run Diagnostics.bat'
Assert-ZipContains -Entries $ZipEntries -LeafName 'diagnose.ps1'
Assert-ZipContains -Entries $ZipEntries -LeafName 'RELEASE-MANIFEST.json'
Assert-ZipDoesNotContain -Entries $ZipEntries -LeafName 'server.local.ps1'

$LauncherText = Get-Content -Raw -Encoding UTF8 -Path $PowerShellLauncher
Assert-TextContains -Text $LauncherText -Expected 'Restart-ExistingScreenTransBackend' -Label 'start-packaged.ps1'
Assert-TextContains -Text $LauncherText -Expected 'OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS' -Label 'start-packaged.ps1'
Assert-TextContains -Text $LauncherText -Expected 'openai_compatible_text_retry_enabled' -Label 'start-packaged.ps1'
Assert-TextDoesNotContain -Text $LauncherText -Unexpected $ForbiddenApiKeyName -Label 'start-packaged.ps1'
Assert-TextDoesNotContain -Text $LauncherText -Unexpected $ForbiddenKeyPrefix -Label 'start-packaged.ps1'

$DiagnosticsText = Get-Content -Raw -Encoding UTF8 -Path $DiagnosticsScript
Assert-TextContains -Text $DiagnosticsText -Expected 'client smoke test' -Label 'diagnose.ps1'
Assert-TextContains -Text $DiagnosticsText -Expected 'backend smoke test' -Label 'diagnose.ps1'
Assert-TextContains -Text $DiagnosticsText -Expected 'running backend health' -Label 'diagnose.ps1'
Assert-TextDoesNotContain -Text $DiagnosticsText -Unexpected $ForbiddenApiKeyName -Label 'diagnose.ps1'
Assert-TextDoesNotContain -Text $DiagnosticsText -Unexpected $ForbiddenKeyPrefix -Label 'diagnose.ps1'

$ReadmeText = Get-Content -Raw -Encoding UTF8 -Path $Readme
Assert-TextContains -Text $ReadmeText -Expected 'Start ScreenTrans.bat' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'ScreenTransLauncher.exe' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'ScreenTrans.exe' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'API Key' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'server.local.ps1' -Label 'README.txt'

$TrialGuideText = Get-Content -Raw -Encoding UTF8 -Path $TrialGuide
Assert-TextContains -Text $TrialGuideText -Expected 'ScreenTrans' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'ScreenTransLauncher.exe' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'Start ScreenTrans.bat' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'API Key' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F1' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F2' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F3' -Label 'TRIAL-GUIDE.txt'
Assert-TextDoesNotContain -Text $TrialGuideText -Unexpected $ForbiddenKeyPrefix -Label 'TRIAL-GUIDE.txt'

$ManifestText = Get-Content -Raw -Encoding UTF8 -Path $ReleaseManifest
$ManifestPayload = $ManifestText | ConvertFrom-Json
Assert-TextContains -Text $ManifestText -Expected 'ScreenTransLauncher.exe' -Label 'RELEASE-MANIFEST.json'
Assert-TextContains -Text $ManifestText -Expected 'app\\ScreenTrans.exe' -Label 'RELEASE-MANIFEST.json'
Assert-TextContains -Text $ManifestText -Expected 'backend\\ScreenTransBackend.exe' -Label 'RELEASE-MANIFEST.json'
Assert-TextDoesNotContain -Text $ManifestText -Unexpected $ForbiddenApiKeyName -Label 'RELEASE-MANIFEST.json'
Assert-TextDoesNotContain -Text $ManifestText -Unexpected $ForbiddenKeyPrefix -Label 'RELEASE-MANIFEST.json'
if ([string]::IsNullOrWhiteSpace([string]$ManifestPayload.version)) {
    throw 'RELEASE-MANIFEST.json is missing version'
}
foreach ($FileEntry in $ManifestPayload.files) {
    if ([string]::IsNullOrWhiteSpace([string]$FileEntry.sha256)) {
        throw ('RELEASE-MANIFEST.json file entry is missing sha256: ' + $FileEntry.path)
    }
    if (([string]$FileEntry.sha256).Length -ne 64) {
        throw ('RELEASE-MANIFEST.json file entry has invalid sha256: ' + $FileEntry.path)
    }
}

if (-not $SkipExeSmoke) {
    Invoke-ExecutableSmokeTest -FilePath $LauncherExe -Label 'Launcher executable'
    Invoke-ExecutableSmokeTest -FilePath $ClientExe -Label 'Client executable'
    Invoke-ExecutableSmokeTest -FilePath $BackendExe -Label 'Backend executable'
}

Write-Host ('Release verification passed: ' + $PackageRoot)
Write-Host ('Portable zip: ' + $ZipPath)
