from __future__ import annotations

from typing import Protocol

from server.app.schemas.translate import TranslateImageResponse
from server.app.services.image_validation import UploadedImage


class ImageTranslationProvider(Protocol):
    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
        translation_mode: str = "vision",
    ) -> TranslateImageResponse: ...
