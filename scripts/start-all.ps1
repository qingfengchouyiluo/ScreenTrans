param(
    [string]$BackendHost = "127.0.0.1",
    [int]$BackendPort = 8000,
    [switch]$Restart,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Resolve-ProjectPython {
    param([string]$ProjectRoot)

    $LocalPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path $LocalPython) {
        return $LocalPython
    }

    try {
        $WorktreeLines = & git worktree list --porcelain 2>$null
        foreach ($Line in $WorktreeLines) {
            if (-not $Line.StartsWith("worktree ")) {
                continue
            }

            $WorktreeRoot = $Line.Substring("worktree ".Length).Trim()
            if (-not $WorktreeRoot) {
                continue
            }

            $Candidate = Join-Path $WorktreeRoot ".venv\Scripts\python.exe"
            if (Test-Path $Candidate) {
                return $Candidate
            }
        }
    }
    catch {
        # Fall back to PATH below when Git is unavailable or not a worktree.
    }

    return "python"
}

$Python = Resolve-ProjectPython -ProjectRoot $Root
if ($DryRun) {
    Write-Host "DryRun: python=$Python"
}

$BackendUrl = "http://{0}:{1}" -f $BackendHost, $BackendPort
$LocalConfig = Join-Path $PSScriptRoot "server.local.ps1"
$LocalConfigLoaded = $false

function Get-Utf8Text {
    param([string]$Base64)
    return [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($Base64))
}

function Write-Utf8Text {
    param(
        [string]$Base64,
        [string]$Suffix = ""
    )
    Write-Host ((Get-Utf8Text -Base64 $Base64) + $Suffix)
}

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

function Stop-LocalScreenTransProcesses {
    if ($DryRun) {
        Write-Host "DryRun: would stop local ScreenTrans client/backend processes"
        return
    }

    $RootPattern = [regex]::Escape($Root)
    $Targets = @(
        Get-CimInstance Win32_Process |
        Where-Object {
            $_.CommandLine -and
            $_.CommandLine -match $RootPattern -and
            (
                $_.CommandLine -match "client\.app\.main" -or
                $_.CommandLine -match "server\.app\.main"
            )
        } |
        Select-Object -ExpandProperty ProcessId
    )

    foreach ($ProcessId in $Targets) {
        try {
            Stop-Process -Id $ProcessId -Force -ErrorAction Stop
        }
        catch {
            Write-Host ("Unable to stop process {0}: {1}" -f $ProcessId, $_.Exception.Message)
        }
    }

    if ($Targets.Count -gt 0) {
        Start-Sleep -Milliseconds 1000
        Write-Host ("Restart mode stopped {0} local ScreenTrans process(es)." -f $Targets.Count)
    }
}

function Load-LocalServerConfig {
    if ($LocalConfigLoaded) {
        return
    }

    if (Test-Path $LocalConfig) {
        . $LocalConfig
        Write-Utf8Text -Base64 "5bey5Yqg6L295pys5Zyw5ZCO56uv6YWN572u44CC"
    }

    $script:LocalConfigLoaded = $true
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

function Restart-ExistingScreenTransBackend {
    param([object]$Health)

    if ($DryRun) {
        Write-Host "DryRun: would restart existing backend with local config"
        return $true
    }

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

function Start-Backend {
    if ($DryRun) {
        Write-Host "DryRun: would start backend"
        return
    }

    Load-LocalServerConfig

    $Arguments = @(
        "-m",
        "uvicorn",
        "server.app.main:app",
        "--host",
        $BackendHost,
        "--port",
        [string]$BackendPort,
        "--reload"
    )
    Start-Process -FilePath $Python -ArgumentList $Arguments -WindowStyle Hidden -WorkingDirectory $Root
}

function Wait-BackendReady {
    if ($DryRun) {
        return
    }

    $Deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $Deadline) {
        if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
            Write-Utf8Text -Base64 "5ZCO56uv5bey5bCx57uq77ya" -Suffix $BackendUrl
            return
        }

        Start-Sleep -Milliseconds 500
    }

    Write-Utf8Text -Base64 "5ZCO56uv5ZCv5Yqo562J5b6F6LaF5pe277yM5LuN5Lya57un57ut5ZCv5Yqo5a6i5oi356uv44CC"
}

function Start-Client {
    if ($DryRun) {
        Write-Host "DryRun: would start client"
        return
    }

    & $Python -m client.app.main
}

Load-LocalServerConfig

if ($Restart) {
    Stop-LocalScreenTransProcesses
}

if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
    if ($DryRun) {
        Write-Utf8Text -Base64 "5qOA5rWL5Yiw5ZCO56uv5bey57uP6L+Q6KGM77ya" -Suffix $BackendUrl
    }
    else {
        $Health = Get-BackendHealth
        if (Test-BackendMatchesLocalConfig -Health $Health) {
            Write-Utf8Text -Base64 "5qOA5rWL5Yiw5ZCO56uv5bey57uP6L+Q6KGM77ya" -Suffix $BackendUrl
        }
        elseif (Restart-ExistingScreenTransBackend -Health $Health) {
            Start-Backend
            Wait-BackendReady
        }
        else {
            Write-Host "Existing backend was not restarted. The client will start, but translation may still use the old provider."
        }
    }
}
else {
    Write-Utf8Text -Base64 "5ZCO56uv5pyq6L+Q6KGM77yM5YeG5aSH5ZCv5Yqo5ZCO56uv77ya" -Suffix $BackendUrl
    Start-Backend
    Wait-BackendReady
}

Write-Utf8Text -Base64 "5YeG5aSH5ZCv5Yqo5a6i5oi356uv44CC"
Start-Client
