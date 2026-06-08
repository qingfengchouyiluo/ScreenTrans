param(
    [string]$BackendHost = "127.0.0.1",
    [int]$BackendPort = 8000,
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

function Start-Backend {
    if ($DryRun) {
        Write-Host "DryRun: would start backend"
        return
    }

    $LocalConfig = Join-Path $PSScriptRoot "server.local.ps1"
    if (Test-Path $LocalConfig) {
        . $LocalConfig
        Write-Utf8Text -Base64 "5bey5Yqg6L295pys5Zyw5ZCO56uv6YWN572u44CC"
    }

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

if (Test-TcpPortOpen -HostName $BackendHost -Port $BackendPort) {
    Write-Utf8Text -Base64 "5qOA5rWL5Yiw5ZCO56uv5bey57uP6L+Q6KGM77ya" -Suffix $BackendUrl
}
else {
    Write-Utf8Text -Base64 "5ZCO56uv5pyq6L+Q6KGM77yM5YeG5aSH5ZCv5Yqo5ZCO56uv77ya" -Suffix $BackendUrl
    Start-Backend
    Wait-BackendReady
}

Write-Utf8Text -Base64 "5YeG5aSH5ZCv5Yqo5a6i5oi356uv44CC"
Start-Client
