from __future__ import annotations

import pytest
import httpx

from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation import client as client_module
from client.app.translation.client import TranslationApiClient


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
        client_version="0.1.0",
    )

    assert requests[0].url == "http://127.0.0.1:8000/v1/translate-image"
    assert result.request_id == "mock_123"
    assert result.image_width == 120
    assert result.image_height == 80
    assert result.blocks[0].bbox == [12, 16, 96, 24]
    assert result.blocks[0].translated_text == "模拟翻译文本"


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
            client_version="0.1.0",
        )
    except RuntimeError as exc:
        assert "翻译请求失败，状态码 500" in str(exc)
    else:
        raise AssertionError("Expected translation failure")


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
            client_version="0.1.0",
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
            client_version="0.1.0",
        )

    message = str(exc_info.value)
    assert "翻译请求超过 45 秒仍未完成" in message
    assert "后端已经连接" in message
    assert "上游模型或 API 可能响应较慢" in message


def test_translation_api_client_default_timeout_supports_slow_vision_models():
    assert client_module.DEFAULT_TRANSLATION_TIMEOUT_SECONDS == 120.0


def test_translation_api_client_reads_backend_health_provider():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "app": "Screenshot Translator API",
                "version": "0.1.0",
                "provider": "openai_compatible",
                "real_api": True,
                "provider_configured": True,
                "openai_compatible_base_url": "http://127.0.0.1:8317/v1",
                "openai_compatible_model": "local-file-model",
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
