from __future__ import annotations

from io import BytesIO

import pytest
import httpx
from PIL import Image

from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation import client as client_module
from client.app.translation.client import TranslationApiClient


def make_png(width: int, height: int) -> bytes:
    image = Image.new("RGB", (width, height), color=(255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_translation_api_client_uploads_screenshot_and_parses_blocks():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        content = request.content
        assert b"target_language" in content
        assert b"zh-CN" in content
        assert b"screenshot.png" in content
        return httpx.Response(
            200,
            json={
                "request_id": "mock_123",
                "source_language": "auto",
                "target_language": "zh-CN",
                "image_width": 120,
                "image_height": 80,
                "blocks": [
                    {
                        "id": "block-1",
                        "bbox": [12, 16, 96, 24],
                        "source_text": "Mock source text",
                        "translated_text": "模拟翻译文本",
                        "confidence": 0.99,
                    }
                ],
                "diagnostics": {
                    "provider": "openai_compatible",
                    "model": "local-vision-model",
                    "real_api": True,
                    "image_width": 120,
                    "image_height": 80,
                    "block_count": 1,
                    "parser_fallback_used": True,
                    "parser_mode": "markdown_fence",
                    "error_type": None,
                    "retry_count": 1,
                    "retry_succeeded": True,
                    "zero_blocks": False,
                },
            },
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000",
        http_client=http_client,
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"fake-png",
    )

    result = api_client.translate_image(
        screenshot=screenshot,
        target_language="zh-CN",
        client_version="0.2.0-rc1",
    )

    assert requests[0].url == "http://127.0.0.1:8000/v1/translate-image"
    assert requests[0].extensions["timeout"]["read"] == 120.0
    assert result.request_id == "mock_123"
    assert result.image_width == 120
    assert result.image_height == 80
    assert result.blocks[0].bbox == [12, 16, 96, 24]
    assert result.blocks[0].translated_text == "模拟翻译文本"
    assert result.diagnostics is not None
    assert result.diagnostics.provider == "openai_compatible"
    assert result.diagnostics.model == "local-vision-model"
    assert result.diagnostics.real_api is True
    assert result.diagnostics.block_count == 1
    assert result.diagnostics.parser_fallback_used is True
    assert result.diagnostics.parser_mode == "markdown_fence"
    assert result.diagnostics.error_type is None
    assert result.diagnostics.retry_count == 1
    assert result.diagnostics.retry_succeeded is True
    assert result.diagnostics.zero_blocks is False
    assert result.diagnostics.translation_mode == "vision"


def test_translation_api_client_sends_translation_mode_and_parses_ocr_diagnostics():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        content = request.content
        assert b"translation_mode" in content
        assert b"ocr_text" in content
        return httpx.Response(
            200,
            json={
                "request_id": "openai_compatible_ocr_123",
                "source_language": "auto",
                "target_language": "zh-CN",
                "image_width": 120,
                "image_height": 80,
                "blocks": [],
                "diagnostics": {
                    "provider": "openai_compatible",
                    "model": "local-text-model",
                    "real_api": True,
                    "image_width": 120,
                    "image_height": 80,
                    "block_count": 0,
                    "parser_fallback_used": False,
                    "parser_mode": "ocr_no_text",
                    "translation_mode": "ocr_text",
                    "zero_blocks": True,
                    "ocr_ms": 42,
                    "text_translation_ms": 0,
                    "model_call_ms": 0,
                    "parse_ms": 0,
                    "ocr_raw_block_count": 8,
                    "ocr_merged_block_count": 3,
                    "ocr_prompt_block_count": 2,
                },
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"fake-png",
    )

    result = api_client.translate_image(
        screenshot=screenshot,
        target_language="zh-CN",
        client_version="0.2.0-rc1",
        translation_mode="ocr_text",
    )

    assert requests[0].url == "http://127.0.0.1:8000/v1/translate-image"
    assert requests[0].extensions["timeout"]["read"] == 65.0
    assert result.request_id == "openai_compatible_ocr_123"
    assert result.diagnostics is not None
    assert result.diagnostics.translation_mode == "ocr_text"
    assert result.diagnostics.ocr_ms == 42
    assert result.diagnostics.text_translation_ms == 0
    assert result.diagnostics.ocr_raw_block_count == 8
    assert result.diagnostics.ocr_merged_block_count == 3
    assert result.diagnostics.ocr_prompt_block_count == 2


def test_translation_api_client_optimizes_large_upload_and_scales_bboxes():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        uploaded_png = _extract_uploaded_png(request.content)
        with Image.open(BytesIO(uploaded_png)) as image:
            assert image.size == (1600, 900)

        return httpx.Response(
            200,
            json={
                "request_id": "openai_compatible_123",
                "source_language": "auto",
                "target_language": "zh-CN",
                "image_width": 1600,
                "image_height": 900,
                "blocks": [
                    {
                        "id": "block-1",
                        "bbox": [160, 90, 320, 180],
                        "source_text": "Hello",
                        "translated_text": "你好",
                        "confidence": 0.99,
                    }
                ],
                "diagnostics": {
                    "provider": "openai_compatible",
                    "model": "local-vision-model",
                    "real_api": True,
                    "image_width": 1600,
                    "image_height": 900,
                    "block_count": 1,
                    "parser_fallback_used": False,
                    "parser_mode": "strict_json",
                    "error_type": None,
                    "retry_count": 0,
                    "retry_succeeded": False,
                    "zero_blocks": False,
                    "backend_total_ms": 2500,
                    "model_call_ms": 2200,
                    "parse_ms": 12,
                },
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=3200, height=1800),
        width=3200,
        height=1800,
        png_bytes=make_png(3200, 1800),
    )

    result = api_client.translate_image(
        screenshot=screenshot,
        target_language="zh-CN",
        client_version="0.2.0-rc1",
    )

    assert requests[0].url == "http://127.0.0.1:8000/v1/translate-image"
    assert result.image_width == 3200
    assert result.image_height == 1800
    assert result.blocks[0].bbox == [320, 180, 640, 360]
    assert result.diagnostics is not None
    assert result.diagnostics.image_width == 3200
    assert result.diagnostics.image_height == 1800
    assert result.diagnostics.original_image_width == 3200
    assert result.diagnostics.original_image_height == 1800
    assert result.diagnostics.upload_image_width == 1600
    assert result.diagnostics.upload_image_height == 900
    assert result.diagnostics.image_optimized is True
    assert result.diagnostics.original_image_bytes == len(screenshot.png_bytes)
    assert result.diagnostics.upload_image_bytes is not None
    assert result.diagnostics.upload_image_bytes < len(screenshot.png_bytes)
    assert result.diagnostics.client_prepare_ms is not None
    assert result.diagnostics.client_http_ms is not None
    assert result.diagnostics.client_total_ms is not None
    assert result.diagnostics.backend_total_ms == 2500
    assert result.diagnostics.model_call_ms == 2200
    assert result.diagnostics.parse_ms == 12


def test_translation_api_client_raises_clear_error_for_server_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="backend failed")

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    try:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )
    except RuntimeError as exc:
        assert "翻译请求失败，状态码 500" in str(exc)
    else:
        raise AssertionError("Expected translation failure")


def test_translation_api_client_translates_missing_api_config_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "detail": (
                    "OpenAI-compatible provider requires missing configuration: "
                    "OPENAI_COMPATIBLE_BASE_URL, OPENAI_COMPATIBLE_API_KEY, "
                    "OPENAI_COMPATIBLE_MODEL."
                )
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    try:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "API 配置不完整" in message
        assert "Base URL、API Key 和模型名称" in message
        assert "自动重新加载配置" in message
        assert "保存后重启后端" not in message
    else:
        raise AssertionError("Expected missing API configuration error")


def test_translation_api_client_preserves_model_response_format_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            502,
            json={"detail": "模型返回内容格式错误：不是有效 JSON。"},
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    try:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "模型返回内容格式错误" in message
        assert "请检查当前模型是否支持图片理解和 JSON 输出" in message
    else:
        raise AssertionError("Expected model response format error")


def test_translation_api_client_raises_clear_error_for_connection_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    try:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )
    except RuntimeError as exc:
        assert "无法连接翻译后端 http://127.0.0.1:8000" in str(exc)
        assert "请先启动后端再重试" in str(exc)
    else:
        raise AssertionError("Expected translation connection failure")


def test_translation_api_client_raises_clear_error_for_translation_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        timeout_seconds=45,
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    with pytest.raises(RuntimeError) as exc_info:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )

    message = str(exc_info.value)
    assert "翻译请求超过 45 秒仍未完成" in message
    assert "后端已经连接" in message
    assert "上游模型或 API 可能响应较慢" in message


def test_translation_api_client_raises_mode_specific_error_for_ocr_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.extensions["timeout"]["read"] == 10.0
        raise httpx.ReadTimeout("timed out", request=request)

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ocr_timeout_seconds=10,
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    with pytest.raises(RuntimeError) as exc_info:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
            translation_mode="ocr_text",
        )

    message = str(exc_info.value)
    assert "OCR 快速模式超过 10 秒仍未完成" in message
    assert "可能慢在 OCR 识别、文本模型翻译或中转服务" in message
    assert "切换更快的文本翻译模型" in message


def test_translation_api_client_default_timeout_supports_slow_vision_models():
    assert client_module.DEFAULT_TRANSLATION_TIMEOUT_SECONDS == 120.0
    assert client_module.DEFAULT_OCR_TRANSLATION_TIMEOUT_SECONDS == 65.0


def test_translation_api_client_raises_clear_error_for_malformed_success_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": "payload"})

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=1, height=1),
        width=1,
        height=1,
        png_bytes=b"fake-png",
    )

    try:
        api_client.translate_image(
            screenshot=screenshot,
            target_language="en",
            client_version="0.2.0-rc1",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "后端返回格式错误" in message
        assert "request_id" in message
    else:
        raise AssertionError("Expected malformed backend payload error")


def test_translation_api_client_reads_backend_health_provider():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "app": "ScreenTrans API",
                "version": "0.2.0-rc1",
                "provider": "openai_compatible",
                "real_api": True,
                "provider_configured": True,
                "openai_compatible_base_url": "http://127.0.0.1:8317/v1",
                "openai_compatible_model": "local-file-model",
                "openai_compatible_text_model": "local-text-model",
                "openai_compatible_effective_text_model": "local-text-model",
                "openai_compatible_text_timeout_seconds": 18.5,
                "openai_compatible_text_retry_enabled": True,
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    health = api_client.get_backend_health()

    assert requests[0].url == "http://127.0.0.1:8000/health"
    assert health.status == "ok"
    assert health.provider == "openai_compatible"
    assert health.real_api is True
    assert health.provider_configured is True
    assert health.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert health.openai_compatible_model == "local-file-model"
    assert health.openai_compatible_text_model == "local-text-model"
    assert health.openai_compatible_effective_text_model == "local-text-model"
    assert health.openai_compatible_text_timeout_seconds == 18.5
    assert health.openai_compatible_text_retry_enabled is True


def test_translation_api_client_reads_provider_check_result_without_secret():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "ok": True,
                "provider": "openai_compatible",
                "real_api": True,
                "base_url": "http://127.0.0.1:8317/v1",
                "model": "local-text-model",
                "elapsed_ms": 42,
                "message": "OpenAI 兼容接口测试通过。",
                "error_type": None,
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = api_client.check_provider()

    assert requests[0].url == "http://127.0.0.1:8000/health/provider-check"
    assert result.ok is True
    assert result.provider == "openai_compatible"
    assert result.real_api is True
    assert result.base_url == "http://127.0.0.1:8317/v1"
    assert result.model == "local-text-model"
    assert result.elapsed_ms == 42
    assert result.message == "OpenAI 兼容接口测试通过。"
    assert result.error_type is None


def test_translation_api_client_reload_backend_config_returns_health():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "status": "reloaded",
                "app": "ScreenTrans API",
                "version": "0.2.0-rc1",
                "provider": "openai_compatible",
                "real_api": True,
                "provider_configured": True,
                "openai_compatible_base_url": "http://127.0.0.1:8317/v1",
                "openai_compatible_model": "local-file-model",
                "openai_compatible_text_model": "local-text-model",
                "openai_compatible_effective_text_model": "local-text-model",
                "openai_compatible_text_timeout_seconds": 18.5,
                "openai_compatible_text_retry_enabled": True,
            },
        )

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    health = api_client.reload_backend_config()

    assert requests[0].method == "POST"
    assert requests[0].url == "http://127.0.0.1:8000/health/reload-config"
    assert health.status == "reloaded"
    assert health.provider == "openai_compatible"
    assert health.openai_compatible_model == "local-file-model"
    assert health.openai_compatible_effective_text_model == "local-text-model"


def test_translation_api_client_raises_clear_error_for_health_connection_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    api_client = TranslationApiClient(
        backend_url="http://127.0.0.1:8000/",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    try:
        api_client.get_backend_health()
    except RuntimeError as exc:
        assert "无法连接后端健康检查接口" in str(exc)
    else:
        raise AssertionError("Expected backend health connection failure")


def _extract_uploaded_png(content: bytes) -> bytes:
    start_marker = b"\x89PNG\r\n\x1a\n"
    end_marker = b"IEND\xaeB`\x82"
    start = content.index(start_marker)
    end = content.index(end_marker, start) + len(end_marker)
    return content[start:end]
