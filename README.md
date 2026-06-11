# ScreenTrans

ScreenTrans is a Windows desktop utility for screenshot capture, annotation, pinning, and screenshot translation.

The current MVP supports global hotkeys, screenshot selection, annotation, clipboard copy, pinned screenshots, OpenAI-compatible translation providers, OCR fast mode, local API configuration, translation history, diagnostics, and Windows portable packaging.

## Project Layout

```text
client/    Python + PySide6 desktop client
server/    FastAPI backend gateway
docs/      Product, API, and usage notes
scripts/   PowerShell run/build helpers
```

## Requirements

- Windows 10 or later
- Python 3.11 or later

## Setup

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r client\requirements.txt -r server\requirements.txt
```

## Run The Client

```powershell
.\scripts\run-client.ps1
```

Smoke test without opening the desktop app:

```powershell
python -m client.app.main --smoke-test
```

## Run The Server

```powershell
.\scripts\run-server.ps1
```

Then open:

```text
http://127.0.0.1:8000/health
```

Smoke test without starting a long-running server:

```powershell
python -m server.app.main --smoke-test
```

## One-Click Local Start

To start the backend and client together:

```powershell
.\scripts\start-all.ps1
```

The script checks `127.0.0.1:8000` first. If the backend is already running, it only starts the client. If the backend is not running, it starts the backend in the background and then opens the client.

If the backend is already running but its provider/model/text-model configuration does not match the current local config, the script restarts the ScreenTrans backend so the saved API settings take effect.

Dry-run mode is available for script verification without opening the app:

```powershell
.\scripts\start-all.ps1 -DryRun
```

Backend translation provider selection:

```powershell
$env:TRANSLATION_PROVIDER = "mock"
.\scripts\run-server.ps1
```

Supported backend providers:

- `mock`: deterministic mock OCR and translation blocks.
- `openai_compatible`: a local or self-hosted OpenAI-compatible vision model API.

OpenAI-compatible provider configuration:

For normal use, save the OpenAI-compatible provider config once:

```powershell
.\scripts\configure-openai-compatible.ps1
```

After that, start the backend normally:

```powershell
.\scripts\run-server.ps1
```

The configuration is saved to `scripts\server.local.ps1`, which is ignored by Git.

Temporary one-window configuration is also supported:

```powershell
$env:TRANSLATION_PROVIDER = "openai_compatible"
$env:OPENAI_COMPATIBLE_BASE_URL = "http://127.0.0.1:8317/v1"
$env:OPENAI_COMPATIBLE_API_KEY = "<your local reverse proxy key>"
$env:OPENAI_COMPATIBLE_MODEL = "<your vision model name>"
$env:OPENAI_COMPATIBLE_TEXT_MODEL = "<your faster text model name>"
.\scripts\run-server.ps1
```

CPAMC-style aliases are also supported:

```powershell
$env:TRANSLATION_PROVIDER = "cpamc"
$env:CPAMC_BASE_URL = "http://127.0.0.1:8317/v1"
$env:CPAMC_API_KEY = "<your local reverse proxy key>"
$env:CPAMC_MODEL = "<your vision model name>"
.\scripts\run-server.ps1
```

Standard OpenAI-compatible environment names are also accepted: `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `OPENAI_MODEL`.

Provider API keys are saved only to the local ignored backend config file when using the desktop client's API settings. The OpenAI-compatible provider requires a custom Base URL and does not default to the official OpenAI API.

## Test

```powershell
python -m pytest client\tests server\tests
```

## Build And Verify A Portable Release

Build the Windows portable package:

```powershell
.\scripts\build-windows.ps1
```

The build creates:

```text
dist\windows\ScreenTrans-portable
dist\windows\ScreenTrans-portable.zip
```

The portable package includes:

- `Start ScreenTrans.bat`: normal user startup.
- `Run Diagnostics.bat`: double-click diagnostics for missing files, executable smoke tests, and backend health.
- `RELEASE-MANIFEST.json`: release version, build time, package file list, and excluded secret/image categories.

Verify the generated package:

```powershell
.\scripts\verify-release.ps1
```

The release verifier checks required executables, launchers, diagnostics entrypoints, README, trial guide, release manifest, local-secret exclusions, and packaged executable smoke tests. Real API keys are not included in the repository or release package.

## Brand Assets

The formal app logo and icon assets live under `client/app/assets/`:

- `client/app/assets/brand/screentrans-mark.svg`
- `client/app/assets/brand/screentrans-lockup.svg`
- `client/app/assets/brand/screentrans-lockup.png`
- `client/app/assets/icons/screentrans.ico`
- `client/app/assets/icons/screentrans-*.png`

## Current MVP Status

- Screenshot capture is available with `F1`; confirmed captures are copied to the clipboard and can be annotated before confirmation.
- Pin-to-screen is available with `F2` for the latest confirmed screenshot.
- Screenshot translation is available with `F3` for the latest confirmed screenshot.
- The backend supports `mock`, `openai_compatible`, and `cpamc` translation providers.
- OCR fast mode can use a separate text translation model for better speed.
- The client can save API configuration locally and ask the backend to reload it automatically.
- The portable package includes `Start ScreenTrans.bat`, `Run Diagnostics.bat`, `README.txt`, `TRIAL-GUIDE.txt`, and `RELEASE-MANIFEST.json` for trial users.
- API keys must never be placed in the client.
