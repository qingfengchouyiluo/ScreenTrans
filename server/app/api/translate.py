from __future__ import annotations

from fastapi import APIRouter, File, Form, Request, UploadFile

from server.app.schemas.translate import TranslateImageResponse
from server.app.services.image_validation import validate_uploaded_image
from server.app.services.translation_service import TranslationService

router = APIRouter(tags=["translation"])


@router.post("/v1/translate-image", response_model=TranslateImageResponse)
async def translate_image(
    request: Request,
    image: UploadFile = File(...),
    target_language: str = Form(...),
    source_language: str = Form("auto"),
    render_mode: str = Form("overlay"),
    client_version: str = Form("0.1.0"),
) -> TranslateImageResponse:
    config = request.app.state.config
    uploaded = await validate_uploaded_image(image, max_image_mb=config.max_image_mb)
    service = TranslationService()
    return service.translate_image(
        image=uploaded,
        target_language=target_language,
        source_language=source_language,
    )

