# API Contract

This document tracks the backend API shape for the ScreenTrans screenshot translation service.

Implemented endpoints:

```text
GET /health
POST /v1/translate-image
```

## GET /health

Response:

```json
{
  "status": "ok",
  "app": "ScreenTrans API",
  "version": "0.2.0-rc1",
  "provider": "openai_compatible",
  "real_api": true,
  "provider_configured": true,
  "openai_compatible_base_url": "http://127.0.0.1:8317/v1",
  "openai_compatible_model": "vision-model",
  "openai_compatible_text_model": "text-model",
  "openai_compatible_effective_text_model": "text-model"
}
```

The health response intentionally does not return API keys.

## POST /v1/translate-image

Current stage: provider-backed image translation. The backend can use the default deterministic `mock` provider or an `openai_compatible` provider for a local or self-hosted OpenAI-compatible vision model API.

Request type: `multipart/form-data`

Fields:

- `image`: screenshot image file, PNG preferred.
- `target_language`: required target language code, such as `zh-CN`, `en`, `ja`, `ko`.
- `source_language`: optional source language, default `auto`.
- `render_mode`: optional render mode, default `overlay`.
- `client_version`: optional client version, default `0.2.0-rc1`.

Response:

```json
{
  "request_id": "mock_... or openai_compatible_...",
  "source_language": "auto",
  "target_language": "zh-CN",
  "image_width": 1200,
  "image_height": 800,
  "blocks": [
    {
      "id": "mock-block-1",
      "bbox": [120, 160, 960, 240],
      "source_text": "Mock source text",
      "translated_text": "模拟翻译文本",
      "confidence": 0.99
    }
  ]
}
```

Error responses:

- `400`: invalid or unsupported image.
- `413`: image too large.
- `422`: missing required form fields.

The response returns structured text blocks with bounding boxes so the desktop client can render translated overlays locally in a later phase.

## Provider Configuration

Current supported provider:

- `mock`: deterministic mock OCR and translation blocks.
- `openai_compatible`: a local or self-hosted OpenAI-compatible vision model API.
- `cpamc`: alias for `openai_compatible`.

The backend reads the provider name at startup:

```powershell
$env:TRANSLATION_PROVIDER = "mock"
.\scripts\run-server.ps1
```

OpenAI-compatible provider startup:

```powershell
$env:TRANSLATION_PROVIDER = "openai_compatible"
$env:OPENAI_COMPATIBLE_BASE_URL = "http://127.0.0.1:8317/v1"
$env:OPENAI_COMPATIBLE_API_KEY = "<your local reverse proxy key>"
$env:OPENAI_COMPATIBLE_MODEL = "<your vision model name>"
$env:OPENAI_COMPATIBLE_TEXT_MODEL = "<your faster text model name>"
.\scripts\run-server.ps1
```

CPAMC-style aliases are also supported: `TRANSLATION_PROVIDER=cpamc`, `CPAMC_BASE_URL`, `CPAMC_API_KEY`, `CPAMC_MODEL`, and `CPAMC_TEXT_MODEL`.

Standard OpenAI-compatible environment names are also accepted: `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, and `OPENAI_TEXT_MODEL`.

If `TRANSLATION_PROVIDER` is not set, the backend falls back to `SCREENSHOT_TRANSLATOR_PROVIDER`, then to `mock`.

For normal local use, the desktop client can save the same values to `scripts/server.local.ps1`. This file is ignored by Git and is loaded by `.\scripts\run-server.ps1` before the backend starts.

Unsupported provider names fail at startup with a clear error. Additional OCR or translation API providers should be added under `server/app/providers/` and registered in the provider factory.

The OpenAI-compatible provider uses the standard OpenAI Python SDK with the configured custom Base URL. It sends the screenshot as an image data URL and asks the model to return JSON blocks containing `bbox`, `source_text`, `translated_text`, and `confidence`. It does not provide an official OpenAI fallback URL; the Base URL must be configured explicitly.
