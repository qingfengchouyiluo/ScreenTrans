# API Contract

This document tracks the backend API shape for the screenshot translation service.

Implemented endpoints:

```text
GET /health
POST /v1/translate-image
```

## POST /v1/translate-image

Current stage: mock translation only. The backend reads the uploaded image dimensions and returns a deterministic mock text block. It does not call a real API provider yet.

Request type: `multipart/form-data`

Fields:

- `image`: screenshot image file, PNG preferred.
- `target_language`: required target language code, such as `zh-CN`, `en`, `ja`, `ko`.
- `source_language`: optional source language, default `auto`.
- `render_mode`: optional render mode, default `overlay`.
- `client_version`: optional client version, default `0.1.0`.

Response:

```json
{
  "request_id": "mock_...",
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

The backend reads the provider name at startup:

```powershell
$env:TRANSLATION_PROVIDER = "mock"
.\scripts\run-server.ps1
```

If `TRANSLATION_PROVIDER` is not set, the backend falls back to `SCREENSHOT_TRANSLATOR_PROVIDER`, then to `mock`.

Unsupported provider names fail at startup with a clear error. Real OCR or translation API providers should be added under `server/app/providers/` and registered in the provider factory.
