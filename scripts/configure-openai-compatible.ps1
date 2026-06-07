param(
    [string]$BaseUrl,
    [string]$ApiKey,
    [string]$Model
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Read-RequiredValue {
    param(
        [string]$Prompt,
        [string]$DefaultValue = ""
    )

    while ($true) {
        if ($DefaultValue -ne "") {
            $Value = Read-Host "$Prompt [$DefaultValue]"
            if ([string]::IsNullOrWhiteSpace($Value)) {
                $Value = $DefaultValue
            }
        }
        else {
            $Value = Read-Host $Prompt
        }

        if (-not [string]::IsNullOrWhiteSpace($Value)) {
            return $Value.Trim()
        }

        Write-Host "This value is required."
    }
}

function Escape-PowerShellSingleQuotedString {
    param([string]$Value)
    return $Value.Replace("'", "''")
}

if ([string]::IsNullOrWhiteSpace($BaseUrl)) {
    $BaseUrl = Read-RequiredValue `
        -Prompt "OpenAI-compatible Base URL" `
        -DefaultValue "http://127.0.0.1:8317/v1"
}

if ([string]::IsNullOrWhiteSpace($ApiKey)) {
    $ApiKey = Read-RequiredValue -Prompt "OpenAI-compatible API key"
}

if ([string]::IsNullOrWhiteSpace($Model)) {
    $Model = Read-RequiredValue -Prompt "OpenAI-compatible model name"
}

$ConfigPath = Join-Path $PSScriptRoot "server.local.ps1"
$Lines = @(
    '$env:TRANSLATION_PROVIDER = ''openai_compatible''',
    '$env:OPENAI_COMPATIBLE_BASE_URL = ''' + (Escape-PowerShellSingleQuotedString $BaseUrl) + '''',
    '$env:OPENAI_COMPATIBLE_API_KEY = ''' + (Escape-PowerShellSingleQuotedString $ApiKey) + '''',
    '$env:OPENAI_COMPATIBLE_MODEL = ''' + (Escape-PowerShellSingleQuotedString $Model) + ''''
)

Set-Content -LiteralPath $ConfigPath -Value $Lines -Encoding UTF8

Write-Host "Saved local server config: $ConfigPath"
Write-Host "This file is ignored by Git. Start the backend with: .\scripts\run-server.ps1"
