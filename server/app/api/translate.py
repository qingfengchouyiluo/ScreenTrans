from __future__ import annotations

import time

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from server.app.schemas.translate import TranslateImageResponse
from server.app.services.image_validation import validate_uploaded_image
from shared.version import APP_VERSION

router = APIRouter(tags=["translation"])


@router.post("/v1/translate-image", response_model=TranslateImageResponse)
async def translate_image(
    request: Request,
    image: UploadFile = File(...),
    target_language: str = Form(...),
    source_language: str = Form("auto"),
    render_mode: str = Form("overlay"),
    client_version: str = Form(APP_VERSION),
    translation_mode: str = Form("vision"),
) -> TranslateImageResponse:
    started_at = time.perf_counter()
    config = request.app.state.config
    uploaded = await validate_uploaded_image(image, max_image_mb=config.max_image_mb)
    service = request.app.state.translation_service
    try:
        response = service.translate_image(
            image=uploaded,
            target_language=target_language,
            source_language=source_language,
            translation_mode=translation_mode,
        )
        if response.diagnostics is not None:
            response.diagnostics.backend_total_ms = _elapsed_ms(started_at)
        return response
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _elapsed_ms(started_at: float) -> int:
    return max(0, round((time.perf_counter() - started_at) * 1000))
