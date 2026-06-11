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

if ($DryRun) {
    Write-Host 'DryRun: would verify portable release package'
    Write-Host ('DryRun: package root ' + $PackageRoot)
    Write-Host ('DryRun: portable zip ' + $ZipPath)
    Write-Host 'DryRun: would check launchers, README, trial guide, secret exclusions, and executable smoke tests'
    return
}

$ClientExe = Join-Path $PackageRoot 'ScreenTrans.exe'
$BackendExe = Join-Path $PackageRoot 'ScreenTransBackend.exe'
$BatchLauncher = Join-Path $PackageRoot 'Start ScreenTrans.bat'
$DiagnosticsBatchLauncher = Join-Path $PackageRoot 'Run Diagnostics.bat'
$PowerShellLauncher = Join-Path $PackageRoot 'start-packaged.ps1'
$DiagnosticsScript = Join-Path $PackageRoot 'diagnose.ps1'
$Readme = Join-Path $PackageRoot 'README.txt'
$TrialGuide = Join-Path $PackageRoot 'TRIAL-GUIDE.txt'
$ReleaseManifest = Join-Path $PackageRoot 'RELEASE-MANIFEST.json'
$LocalConfig = Join-Path $PackageRoot 'scripts\server.local.ps1'

Assert-Exists -Path $PackageRoot -Label 'portable package directory'
Assert-Exists -Path $ClientExe -Label 'client executable'
Assert-Exists -Path $BackendExe -Label 'backend executable'
Assert-Exists -Path $BatchLauncher -Label 'batch launcher'
Assert-Exists -Path $DiagnosticsBatchLauncher -Label 'diagnostics batch launcher'
Assert-Exists -Path $PowerShellLauncher -Label 'PowerShell launcher'
Assert-Exists -Path $DiagnosticsScript -Label 'diagnostics script'
Assert-Exists -Path $Readme -Label 'README'
Assert-Exists -Path $TrialGuide -Label 'trial guide'
Assert-Exists -Path $ReleaseManifest -Label 'release manifest'
Assert-Exists -Path $ZipPath -Label 'portable zip'
Assert-NotExists -Path $LocalConfig -Label 'local API config file'

$ZipItem = Get-Item -LiteralPath $ZipPath
if ($ZipItem.Length -le 0) {
    throw ('Portable zip is empty: ' + $ZipPath)
}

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
Assert-TextContains -Text $ReadmeText -Expected 'ScreenTrans.exe' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'API Key' -Label 'README.txt'
Assert-TextContains -Text $ReadmeText -Expected 'server.local.ps1' -Label 'README.txt'

$TrialGuideText = Get-Content -Raw -Encoding UTF8 -Path $TrialGuide
Assert-TextContains -Text $TrialGuideText -Expected 'ScreenTrans' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'Start ScreenTrans.bat' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'API Key' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F1' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F2' -Label 'TRIAL-GUIDE.txt'
Assert-TextContains -Text $TrialGuideText -Expected 'F3' -Label 'TRIAL-GUIDE.txt'
Assert-TextDoesNotContain -Text $TrialGuideText -Unexpected $ForbiddenKeyPrefix -Label 'TRIAL-GUIDE.txt'

$ManifestText = Get-Content -Raw -Encoding UTF8 -Path $ReleaseManifest
$ManifestPayload = $ManifestText | ConvertFrom-Json
Assert-TextContains -Text $ManifestText -Expected 'ScreenTrans.exe' -Label 'RELEASE-MANIFEST.json'
Assert-TextContains -Text $ManifestText -Expected 'ScreenTransBackend.exe' -Label 'RELEASE-MANIFEST.json'
Assert-TextDoesNotContain -Text $ManifestText -Unexpected $ForbiddenApiKeyName -Label 'RELEASE-MANIFEST.json'
Assert-TextDoesNotContain -Text $ManifestText -Unexpected $ForbiddenKeyPrefix -Label 'RELEASE-MANIFEST.json'
if ([string]::IsNullOrWhiteSpace([string]$ManifestPayload.version)) {
    throw 'RELEASE-MANIFEST.json is missing version'
}

if (-not $SkipExeSmoke) {
    Invoke-ExecutableSmokeTest -FilePath $ClientExe -Label 'Client executable'
    Invoke-ExecutableSmokeTest -FilePath $BackendExe -Label 'Backend executable'
}

Write-Host ('Release verification passed: ' + $PackageRoot)
Write-Host ('Portable zip: ' + $ZipPath)
