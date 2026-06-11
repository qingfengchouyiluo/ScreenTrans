from __future__ import annotations

import json

from server.app.providers.openai_compatible_provider import (
    OpenAICompatibleProviderConfig,
    OpenAICompatibleTranslationProvider,
)
from server.app.providers.ocr import OcrTextBlock
from server.app.services.image_validation import UploadedImage


class FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = FakeMessage(content)


class FakeResponse:
    def __init__(self, content: str) -> None:
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, response_content: str | list[str]) -> None:
        if isinstance(response_content, str):
            self.response_contents = [response_content]
        else:
            self.response_contents = list(response_content)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        index = min(len(self.calls) - 1, len(self.response_contents) - 1)
        return FakeResponse(self.response_contents[index])


class FakeChat:
    def __init__(self, response_content: str | list[str]) -> None:
        self.completions = FakeCompletions(response_content)


class FakeOpenAIClient:
    def __init__(self, response_content: str | list[str]) -> None:
        self.chat = FakeChat(response_content)


class RaisingCompletions:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def create(self, **kwargs):
        raise self.exc


class RaisingChat:
    def __init__(self, exc: Exception) -> None:
        self.completions = RaisingCompletions(exc)


class RaisingOpenAIClient:
    def __init__(self, exc: Exception) -> None:
        self.chat = RaisingChat(exc)


class FakeOcrEngine:
    def __init__(self, blocks: list[OcrTextBlock]) -> None:
        self.blocks = blocks
        self.calls: list[UploadedImage] = []

    def recognize(self, image: UploadedImage) -> list[OcrTextBlock]:
        self.calls.append(image)
        return self.blocks


def make_uploaded_image() -> UploadedImage:
    return UploadedImage(
        filename="screen.png",
        content_type="image/png",
        content=b"fake-png",
        width=120,
        height=80,
    )


def make_provider(response_content: str | list[str]) -> tuple[
    OpenAICompatibleTranslationProvider,
    FakeOpenAIClient,
]:
    client = FakeOpenAIClient(response_content)
    provider = OpenAICompatibleTranslationProvider(
        config=OpenAICompatibleProviderConfig(
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-reverse-key",
            model="local-vision-model",
        ),
        openai_client=client,
    )
    return provider, client


def make_provider_with_ocr(
    response_content: str | list[str],
    ocr_blocks: list[OcrTextBlock],
) -> tuple[OpenAICompatibleTranslationProvider, FakeOpenAIClient, FakeOcrEngine]:
    client = FakeOpenAIClient(response_content)
    ocr_engine = FakeOcrEngine(ocr_blocks)
    provider = OpenAICompatibleTranslationProvider(
        config=OpenAICompatibleProviderConfig(
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-reverse-key",
            model="local-vision-model",
            text_model="local-text-model",
        ),
        openai_client=client,
        ocr_engine=ocr_engine,
    )
    return provider, client, ocr_engine


def test_openai_compatible_provider_sends_image_and_parses_json_blocks():
    provider, client = make_provider(
        json.dumps(
            {
                "blocks": [
                    {
                        "bbox": [10, 20, 40, 12],
                        "source_text": "Hello",
                        "translated_text": "你好",
                        "confidence": 0.9,
                    },
                    {
                        "bbox": [5, 50, 55, 16],
                        "source_text": "World",
                        "translated_text": "世界",
                    },
                ]
            }
        )
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
    )

    call = client.chat.completions.calls[0]
    assert call["model"] == "local-vision-model"
    assert call["temperature"] == 0
    assert call["response_format"] == {"type": "json_object"}
    assert call["messages"][0]["role"] == "user"
    content = call["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert "target language: zh-CN" in content[0]["text"]
    assert "source language: auto" in content[0]["text"]
    assert "image_width=120" in content[0]["text"]
    assert "image_height=80" in content[0]["text"]
    assert "Return strict JSON only" in content[0]["text"]
    assert "Do not return Markdown" in content[0]["text"]
    assert "bbox" in content[0]["text"]
    assert "source_text" in content[0]["text"]
    assert "translated_text" in content[0]["text"]
    assert "confidence" in content[0]["text"]
    assert content[1] == {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,ZmFrZS1wbmc="},
    }

    assert result.request_id.startswith("openai_compatible_")
    assert result.source_language == "auto"
    assert result.target_language == "zh-CN"
    assert result.image_width == 120
    assert result.image_height == 80
    assert [block.bbox for block in result.blocks] == [
        [10, 20, 40, 12],
        [5, 50, 55, 16],
    ]
    assert [block.source_text for block in result.blocks] == ["Hello", "World"]
    assert [block.translated_text for block in result.blocks] == ["你好", "世界"]
    assert result.blocks[0].confidence == 0.9
    assert result.blocks[1].confidence == 1.0
    assert result.diagnostics is not None
    assert result.diagnostics.provider == "openai_compatible"
    assert result.diagnostics.model == "local-vision-model"
    assert result.diagnostics.real_api is True
    assert result.diagnostics.image_width == 120
    assert result.diagnostics.image_height == 80
    assert result.diagnostics.block_count == 2
    assert result.diagnostics.parser_fallback_used is False
    assert result.diagnostics.parser_mode == "strict_json"
    assert result.diagnostics.error_type is None
    assert result.diagnostics.retry_count == 0
    assert result.diagnostics.retry_succeeded is False
    assert result.diagnostics.zero_blocks is False
    assert isinstance(result.diagnostics.model_call_ms, int)
    assert isinstance(result.diagnostics.parse_ms, int)
    assert result.diagnostics.retry_model_call_ms is None


def test_openai_compatible_provider_check_connection_uses_text_model_without_key():
    provider, client, _ocr_engine = make_provider_with_ocr(
        json.dumps({"ok": True}),
        [],
    )

    result = provider.check_connection()

    assert result["ok"] is True
    assert result["provider"] == "openai_compatible"
    assert result["real_api"] is True
    assert result["model"] == "local-text-model"
    assert result["base_url"] == "http://127.0.0.1:8317/v1"
    assert result["error_type"] is None
    assert "api_key" not in result
    assert client.chat.completions.calls[0]["model"] == "local-text-model"
    assert client.chat.completions.calls[0]["timeout"] == 30.0


def test_openai_compatible_provider_check_connection_returns_diagnostic_on_error():
    provider = OpenAICompatibleTranslationProvider(
        config=OpenAICompatibleProviderConfig(
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-reverse-key",
            model="local-vision-model",
            text_model="local-text-model",
        ),
        openai_client=RaisingOpenAIClient(ConnectionError("reverse proxy down")),
    )

    result = provider.check_connection()

    assert result["ok"] is False
    assert result["provider"] == "openai_compatible"
    assert result["model"] == "local-text-model"
    assert result["error_type"] == "connection"
    assert "Base URL" in result["message"]
    assert "reverse proxy down" in result["message"]
    assert "local-reverse-key" not in result["message"]
    assert "api_key" not in result


def test_openai_compatible_provider_ocr_fast_mode_translates_text_only():
    provider, client, ocr_engine = make_provider_with_ocr(
        json.dumps(
            {
                "translations": [
                    {"id": "ocr-1", "translated_text": "你好"},
                    {"id": "ocr-2", "translated_text": "世界"},
                ]
            }
        ),
        [
            OcrTextBlock(id="ocr-1", bbox=[10, 20, 40, 12], text="Hello", confidence=0.88),
            OcrTextBlock(id="ocr-2", bbox=[5, 50, 55, 16], text="World", confidence=0.77),
        ],
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
        translation_mode="ocr_text",
    )

    assert len(ocr_engine.calls) == 1
    assert len(client.chat.completions.calls) == 1
    call = client.chat.completions.calls[0]
    assert call["model"] == "local-text-model"
    assert call["timeout"] == 30.0
    assert call["response_format"] == {"type": "json_object"}
    assert call["messages"][0]["role"] == "user"
    content = call["messages"][0]["content"]
    assert isinstance(content, str)
    assert "ScreenTrans OCR fast mode" in content
    assert "image_url" not in content
    assert "Hello" in content
    assert "World" in content

    assert [block.bbox for block in result.blocks] == [
        [10, 20, 40, 12],
        [5, 50, 55, 16],
    ]
    assert [block.source_text for block in result.blocks] == ["Hello", "World"]
    assert [block.translated_text for block in result.blocks] == ["你好", "世界"]
    assert result.blocks[0].confidence == 0.88
    assert result.blocks[1].confidence == 0.77
    assert result.diagnostics is not None
    assert result.diagnostics.translation_mode == "ocr_text"
    assert result.diagnostics.model == "local-text-model"
    assert result.diagnostics.parser_mode == "ocr_text_strict_json"
    assert result.diagnostics.ocr_ms is not None
    assert result.diagnostics.model_call_ms is not None
    assert result.diagnostics.text_translation_ms is not None
    assert result.diagnostics.block_count == 2


def test_openai_compatible_provider_ocr_fast_mode_deduplicates_prompt_text():
    provider, client, _ocr_engine = make_provider_with_ocr(
        json.dumps(
            {
                "translations": [
                    {"id": "ocr-1", "translated_text": "你好世界"},
                    {"id": "ocr-3", "translated_text": "世界"},
                ]
            }
        ),
        [
            OcrTextBlock(
                id="ocr-1",
                bbox=[10, 20, 40, 12],
                text="Hello world",
                confidence=0.88,
            ),
            OcrTextBlock(
                id="ocr-2",
                bbox=[12, 40, 42, 12],
                text=" Hello   world ",
                confidence=0.82,
            ),
            OcrTextBlock(
                id="ocr-3",
                bbox=[5, 60, 55, 16],
                text="World",
                confidence=0.77,
            ),
        ],
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
        translation_mode="ocr_text",
    )

    content = client.chat.completions.calls[0]["messages"][0]["content"]
    assert '"id":"ocr-1"' in content
    assert '"id":"ocr-2"' not in content
    assert '"id":"ocr-3"' in content
    assert [block.id for block in result.blocks] == ["ocr-1", "ocr-2", "ocr-3"]
    assert [block.translated_text for block in result.blocks] == [
        "你好世界",
        "你好世界",
        "世界",
    ]


def test_openai_compatible_provider_ocr_fast_mode_merges_adjacent_lines():
    provider, client, _ocr_engine = make_provider_with_ocr(
        json.dumps(
            {
                "translations": [
                    {"id": "ocr-1", "translated_text": "合并后的段落"},
                ]
            }
        ),
        [
            OcrTextBlock(
                id="ocr-1",
                bbox=[10, 20, 80, 12],
                text="First line",
                confidence=0.9,
            ),
            OcrTextBlock(
                id="ocr-2",
                bbox=[12, 35, 78, 12],
                text="Second line",
                confidence=0.8,
            ),
        ],
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
        translation_mode="ocr_text",
    )

    content = client.chat.completions.calls[0]["messages"][0]["content"]
    assert '"id":"ocr-1"' in content
    assert '"id":"ocr-2"' not in content
    assert len(result.blocks) == 1
    assert result.blocks[0].id == "ocr-1"
    assert result.blocks[0].bbox == [10, 20, 80, 27]
    assert result.blocks[0].source_text == "First line\nSecond line"
    assert result.blocks[0].translated_text == "合并后的段落"
    assert result.blocks[0].confidence == 0.8
    assert result.diagnostics is not None
    assert result.diagnostics.ocr_raw_block_count == 2
    assert result.diagnostics.ocr_merged_block_count == 1
    assert result.diagnostics.ocr_prompt_block_count == 1


def test_openai_compatible_provider_ocr_fast_mode_returns_zero_blocks_without_model_call():
    provider, client, _ocr_engine = make_provider_with_ocr(
        json.dumps({"translations": []}),
        [],
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
        translation_mode="ocr_text",
    )

    assert client.chat.completions.calls == []
    assert result.blocks == []
    assert result.diagnostics is not None
    assert result.diagnostics.translation_mode == "ocr_text"
    assert result.diagnostics.parser_mode == "ocr_no_text"
    assert result.diagnostics.zero_blocks is True
    assert result.diagnostics.ocr_ms is not None
    assert result.diagnostics.text_translation_ms == 0


def test_openai_compatible_provider_ocr_fast_mode_does_not_retry_by_default():
    provider, client, _ocr_engine = make_provider_with_ocr(
        "not json",
        [
            OcrTextBlock(
                id="ocr-1",
                bbox=[10, 20, 40, 12],
                text="Hello",
                confidence=0.88,
            )
        ],
    )

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
            translation_mode="ocr_text",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "模型返回内容格式错误" in message
        assert "模式=ocr_text" in message
        assert "model=local-text-model" in message
        assert "已重试" not in message
    else:
        raise AssertionError("Expected OCR text format error")

    assert len(client.chat.completions.calls) == 1


def test_openai_compatible_provider_retries_format_error_once_and_records_success():
    provider, client = make_provider(
        [
            "not json",
            json.dumps(
                {
                    "blocks": [
                        {
                            "bbox": [10, 20, 40, 12],
                            "source_text": "Hello",
                            "translated_text": "你好",
                            "confidence": 0.9,
                        }
                    ]
                }
            ),
        ]
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
    )

    assert len(client.chat.completions.calls) == 2
    retry_content = client.chat.completions.calls[1]["messages"][0]["content"]
    assert retry_content[0]["type"] == "text"
    assert "Retry after invalid model response" in retry_content[0]["text"]
    assert "strict JSON only" in retry_content[0]["text"]
    assert "local-reverse-key" not in retry_content[0]["text"]
    assert result.blocks[0].translated_text == "你好"
    assert result.diagnostics is not None
    assert result.diagnostics.retry_count == 1
    assert result.diagnostics.retry_succeeded is True
    assert result.diagnostics.error_type is None
    assert isinstance(result.diagnostics.retry_model_call_ms, int)


def test_openai_compatible_provider_marks_zero_blocks_without_retrying():
    provider, client = make_provider(json.dumps({"blocks": []}))

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
    )

    assert len(client.chat.completions.calls) == 1
    assert result.blocks == []
    assert result.diagnostics is not None
    assert result.diagnostics.block_count == 0
    assert result.diagnostics.zero_blocks is True
    assert result.diagnostics.retry_count == 0
    assert result.diagnostics.retry_succeeded is False


def test_openai_compatible_provider_accepts_json_inside_markdown_fence():
    provider, _client = make_provider(
        """```json
{"blocks": [{"bbox": [1, 2, 3, 4], "source_text": "A", "translated_text": "甲"}]}
```"""
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
    )

    assert result.blocks[0].translated_text == "甲"
    assert result.diagnostics is not None
    assert result.diagnostics.parser_fallback_used is True
    assert result.diagnostics.parser_mode == "markdown_fence"


def test_openai_compatible_provider_extracts_json_from_markdown_with_extra_text():
    provider, _client = make_provider(
        """Here is the JSON:

```json
{"blocks": [{"bbox": [1, 2, 3, 4], "source_text": "B", "translated_text": "乙"}]}
```

Done."""
    )

    result = provider.translate_image(
        image=make_uploaded_image(),
        target_language="zh-CN",
        source_language="auto",
    )

    assert result.blocks[0].source_text == "B"
    assert result.blocks[0].translated_text == "乙"
    assert result.diagnostics is not None
    assert result.diagnostics.parser_fallback_used is True
    assert result.diagnostics.parser_mode == "markdown_fence"


def test_openai_compatible_provider_raises_clear_error_for_bad_json():
    provider, _client = make_provider("not json")

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "模型返回内容格式错误" in message
        assert "不是有效 JSON" in message
        assert "错误类型：invalid_json" in message
        assert "provider=openai_compatible" in message
        assert "model=local-vision-model" in message
        assert "120 x 80" in message
        assert "已重试 1 次，最终失败" in message
    else:
        raise AssertionError("Expected JSON parsing error")


def test_openai_compatible_provider_raises_clear_error_for_missing_block_field():
    provider, _client = make_provider(
        json.dumps(
            {
                "blocks": [
                    {
                        "bbox": [10, 20, 40, 12],
                        "source_text": "Hello",
                    }
                ]
            }
        )
    )

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "模型返回内容格式错误" in message
        assert "blocks[0].translated_text" in message
        assert "错误类型：invalid_block_field" in message
    else:
        raise AssertionError("Expected missing translated_text format error")


def test_openai_compatible_provider_raises_clear_error_for_invalid_bbox():
    provider, _client = make_provider(
        json.dumps(
            {
                "blocks": [
                    {
                        "bbox": [10, 20, 0],
                        "source_text": "Hello",
                        "translated_text": "你好",
                    }
                ]
            }
        )
    )

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "模型返回内容格式错误" in message
        assert "blocks[0].bbox" in message
        assert "错误类型：invalid_block_field" in message
    else:
        raise AssertionError("Expected invalid bbox format error")


def test_openai_compatible_provider_raises_clear_error_for_timeout():
    provider = OpenAICompatibleTranslationProvider(
        config=OpenAICompatibleProviderConfig(
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-reverse-key",
            model="local-vision-model",
        ),
        openai_client=RaisingOpenAIClient(TimeoutError("timed out")),
    )

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "OpenAI 兼容翻译接口请求超时" in message
        assert "模型或中转服务响应太慢" in message
        assert "错误类型：timeout" in message
        assert "provider=openai_compatible" in message
        assert "model=local-vision-model" in message
    else:
        raise AssertionError("Expected OpenAI-compatible timeout error")


def test_openai_compatible_provider_raises_clear_error_for_connection_failure():
    provider = OpenAICompatibleTranslationProvider(
        config=OpenAICompatibleProviderConfig(
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-reverse-key",
            model="local-vision-model",
        ),
        openai_client=RaisingOpenAIClient(ConnectionError("connection refused")),
    )

    try:
        provider.translate_image(
            image=make_uploaded_image(),
            target_language="zh-CN",
            source_language="auto",
        )
    except RuntimeError as exc:
        message = str(exc)
        assert "无法连接 OpenAI 兼容翻译接口" in message
        assert "Base URL" in message
        assert "本地反代服务是否启动" in message
        assert "错误类型：connection" in message
        assert "provider=openai_compatible" in message
        assert "model=local-vision-model" in message
    else:
        raise AssertionError("Expected OpenAI-compatible connection error")
