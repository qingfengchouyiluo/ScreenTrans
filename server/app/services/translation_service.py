from __future__ import annotations

from server.app.providers.mock_provider import MockTranslationProvider
from server.app.schemas.translate import TranslateImageResponse
from server.app.services.image_validation import UploadedImage


class TranslationService:
    def __init__(self, provider: MockTranslationProvider | None = None) -> None:
        self._provider = provider or MockTranslationProvider()

    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str = "auto",
    ) -> TranslateImageResponse:
        return self._provider.translate_image(
            image=image,
            target_language=target_language,
            source_language=source_language,
        )

