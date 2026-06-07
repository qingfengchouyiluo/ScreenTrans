# API Contract

This document tracks the backend API shape for the screenshot translation service.

Stage 1 only implements:

```text
GET /health
```

Planned MVP endpoint:

```text
POST /v1/translate-image
```

The planned translation endpoint will accept `multipart/form-data` with a screenshot image and language options. It will return structured text blocks with bounding boxes so the desktop client can render translated overlays locally.

