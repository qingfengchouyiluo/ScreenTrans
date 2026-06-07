# Windows Screenshot Translator

Windows Screenshot Translator is an MVP desktop utility for screenshot capture, pinning, and screenshot translation.

The first development stage only creates the runnable project skeleton. Screenshot selection, pin windows, global hotkeys, and real translation are intentionally left for later phases.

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

Backend translation provider selection:

```powershell
$env:TRANSLATION_PROVIDER = "mock"
.\scripts\run-server.ps1
```

The only supported provider in the current MVP is `mock`. Future real OCR or translation providers should be added on the server side so users never need to enter API keys in the desktop client.

## Test

```powershell
python -m pytest client\tests server\tests
```

## Current MVP Status

- Stage 1 skeleton is present.
- Screenshot capture is not implemented yet.
- Pin-to-screen is not implemented yet.
- Translation is not implemented yet.
- API keys must never be placed in the client.
