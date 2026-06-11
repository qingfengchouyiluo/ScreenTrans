from __future__ import annotations

from base64 import b64decode
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from server.app.main import create_app
from server.app.schemas.translate import TranslateImageResponse


def make_png(width: int = 120, height: int = 80) -> bytes:
    image = Image.new("RGB", (width, height), color=(255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_translate_image_returns_mock_blocks_with_image_dimensions():
    client = TestClient(create_app())

    response = client.post(
        "/v1/translate-image",
        files={"image": ("screen.png", make_png(120, 80), "image/png")},
        data={
            "target_language": "zh-CN",
            "source_language": "auto",
            "render_mode": "overlay",
            "client_version": "0.2.0-rc1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["request_id"].startswith("mock_")
    assert payload["source_language"] == "auto"
    assert payload["target_language"] == "zh-CN"
    assert payload["image_width"] == 120
    assert payload["image_height"] == 80
    assert payload["blocks"] == [
        {
            "id": "mock-block-1",
            "bbox": [12, 16, 96, 24],
            "source_text": "Mock source text",
            "translated_text": "模拟翻译文本",
            "confidence": 0.99,
        }
    ]
    diagnostics = payload["diagnostics"]
    assert diagnostics["provider"] == "mock"
    assert diagnostics["model"] == "mock"
    assert diagnostics["real_api"] is False
    assert diagnostics["image_width"] == 120
    assert diagnostics["image_height"] == 80
    assert diagnostics["block_count"] == 1
    assert diagnostics["parser_fallback_used"] is False
    assert diagnostics["parser_mode"] == "mock"
    assert diagnostics["translation_mode"] == "vision"
    assert diagnostics["error_type"] is None
    assert diagnostics["retry_count"] == 0
    assert diagnostics["retry_succeeded"] is False
    assert diagnostics["zero_blocks"] is False
    assert isinstance(diagnostics["backend_total_ms"], int)
    assert diagnostics["model_call_ms"] == 0
    assert diagnostics["parse_ms"] == 0


def test_translate_image_rejects_invalid_image_upload():
    client = TestClient(create_app())

    response = client.post(
        "/v1/translate-image",
        files={"image": ("bad.txt", b"not an image", "text/plain")},
        data={"target_language": "en"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or unsupported image."


def test_translate_image_rejects_corrupt_png_upload():
    client = TestClient(create_app(), raise_server_exceptions=False)
    corrupt_png = b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/"
        "x8AAwMCAO+/p9sAAAAASUVORK5CYII="
    )

    response = client.post(
        "/v1/translate-image",
        files={"image": ("corrupt.png", corrupt_png, "image/png")},
        data={"target_language": "en"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or unsupported image."


def test_translate_image_requires_target_language():
    client = TestClient(create_app())

    response = client.post(
        "/v1/translate-image",
        files={"image": ("screen.png", make_png(), "image/png")},
        data={},
    )

    assert response.status_code == 422


class RecordingTranslationService:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, str, str, str]] = []

    def translate_image(
        self,
        image,
        target_language: str,
        source_language: str = "auto",
        translation_mode: str = "vision",
    ) -> TranslateImageResponse:
        self.calls.append(
            (
                image.width,
                image.height,
                target_language,
                source_language,
                translation_mode,
            )
        )
        return TranslateImageResponse(
            request_id="custom_123",
            source_language=source_language,
            target_language=target_language,
            image_width=image.width,
            image_height=image.height,
            blocks=[],
        )


class FailingTranslationService:
    def translate_image(
        self,
        image,
        target_language: str,
        source_language: str = "auto",
        translation_mode: str = "vision",
    ) -> TranslateImageResponse:
        raise RuntimeError("模型返回内容格式错误：不是有效 JSON。")


def test_translate_image_uses_app_translation_service():
    app = create_app()
    service = RecordingTranslationService()
    app.state.translation_service = service
    client = TestClient(app)

    response = client.post(
        "/v1/translate-image",
        files={"image": ("screen.png", make_png(120, 80), "image/png")},
        data={
            "target_language": "ja",
            "source_language": "en",
            "translation_mode": "ocr_text",
        },
    )

    assert response.status_code == 200
    assert response.json()["request_id"] == "custom_123"
    assert service.calls == [(120, 80, "ja", "en", "ocr_text")]


def test_translate_image_returns_clear_provider_error_detail():
    app = create_app()
    app.state.translation_service = FailingTranslationService()
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/v1/translate-image",
        files={"image": ("screen.png", make_png(120, 80), "image/png")},
        data={
            "target_language": "ja",
            "source_language": "en",
        },
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "模型返回内容格式错误：不是有效 JSON。"
