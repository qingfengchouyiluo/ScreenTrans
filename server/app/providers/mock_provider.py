from __future__ import annotations

from uuid import uuid4

from server.app.schemas.translate import (
    TranslateImageResponse,
    TranslationBlock,
    TranslationDiagnostics,
)
from server.app.services.image_validation import UploadedImage


class MockTranslationProvider:
    def check_connection(self) -> dict[str, object]:
        return {
            "ok": True,
            "provider": "mock",
            "real_api": False,
            "base_url": "",
            "model": "mock",
            "elapsed_ms": 0,
            "message": "当前使用模拟翻译 provider，后端可用，但不会调用真实 API。",
            "error_type": None,
        }

    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
        translation_mode: str = "vision",
    ) -> TranslateImageResponse:
        block_width = max(1, int(image.width * 0.8))
        block_height = max(1, int(image.height * 0.3))
        x = max(0, int(image.width * 0.1))
        y = max(0, int(image.height * 0.2))

        return TranslateImageResponse(
            request_id=f"mock_{uuid4().hex}",
            source_language=source_language,
            target_language=target_language,
            image_width=image.width,
            image_height=image.height,
            blocks=[
                TranslationBlock(
                    id="mock-block-1",
                    bbox=[x, y, block_width, block_height],
                    source_text="Mock source text",
                    translated_text="模拟翻译文本",
                    confidence=0.99,
                )
            ],
            diagnostics=TranslationDiagnostics(
                provider="mock",
                model="mock",
                real_api=False,
                image_width=image.width,
                image_height=image.height,
                block_count=1,
                parser_fallback_used=False,
                parser_mode="mock",
                translation_mode=translation_mode,
                error_type=None,
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=False,
                model_call_ms=0,
                parse_ms=0,
                retry_model_call_ms=None,
            ),
        )
