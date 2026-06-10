from __future__ import annotations

from server.app.providers.base import ImageTranslationProvider
from server.app.schemas.translate import TranslateImageResponse
from server.app.services.image_validation import UploadedImage


class TranslationService:
    def __init__(self, provider: ImageTranslationProvider) -> None:
        self._provider = provider

    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str = "auto",
        translation_mode: str = "vision",
    ) -> TranslateImageResponse:
        return self._provider.translate_image(
            image=image,
            target_language=target_language,
            source_language=source_language,
            translation_mode=translation_mode,
        )
