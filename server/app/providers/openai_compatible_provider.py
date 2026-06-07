from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from server.app.schemas.translate import TranslateImageResponse, TranslationBlock
from server.app.services.image_validation import UploadedImage


@dataclass(frozen=True)
class OpenAICompatibleProviderConfig:
    base_url: str
    api_key: str
    model: str


class OpenAICompatibleTranslationProvider:
    def __init__(
        self,
        config: OpenAICompatibleProviderConfig,
        openai_client: Any | None = None,
    ) -> None:
        self._config = config
        self._client = openai_client

    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
    ) -> TranslateImageResponse:
        try:
            response = self._get_client().chat.completions.create(
                model=self._config.model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": _build_prompt(
                                    target_language=target_language,
                                    source_language=source_language,
                                    image_width=image.width,
                                    image_height=image.height,
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": _image_data_url(image),
                                },
                            },
                        ],
                    }
                ],
            )
        except Exception as exc:
            raise _format_openai_request_error(exc) from exc

        content = _extract_response_content(response)
        payload = _parse_json_content(content)
        blocks = _parse_blocks(payload)

        return TranslateImageResponse(
            request_id=f"openai_compatible_{uuid4().hex}",
            source_language=source_language,
            target_language=target_language,
            image_width=image.width,
            image_height=image.height,
            blocks=blocks,
        )

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "The openai package is required for the OpenAI-compatible "
                "provider. Install server requirements and try again."
            ) from exc

        self._client = OpenAI(
            api_key=self._config.api_key,
            base_url=self._config.base_url,
        )
        return self._client


def _build_prompt(
    target_language: str,
    source_language: str,
    image_width: int,
    image_height: int,
) -> str:
    return (
        "You are an OCR and translation engine for a screenshot translation "
        "tool. Detect all readable text regions in the image, translate each "
        "region, and return only valid JSON. "
        f"target language: {target_language}. "
        f"source language: {source_language}. "
        f"image_width={image_width}. image_height={image_height}. "
        "Use pixel coordinates relative to the image. Return this shape: "
        '{"blocks":[{"bbox":[x,y,width,height],"source_text":"...",'
        '"translated_text":"...","confidence":0.0}]}. '
        "bbox values must be integers. confidence should be between 0 and 1. "
        "If no text is found, return {\"blocks\":[]}."
    )


def _image_data_url(image: UploadedImage) -> str:
    encoded = base64.b64encode(image.content).decode("ascii")
    content_type = image.content_type or "image/png"
    return f"data:{content_type};base64,{encoded}"


def _extract_response_content(response: Any) -> str:
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as exc:
        raise RuntimeError(
            "OpenAI-compatible translation response did not contain message content."
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(
            "模型返回内容格式错误：没有返回可读取的 message content。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        )

    return content.strip()


def _parse_json_content(content: str) -> dict[str, Any]:
    cleaned = _strip_markdown_fence(content)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "模型返回内容格式错误：不是有效 JSON。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        ) from exc

    if not isinstance(payload, dict):
        raise RuntimeError(
            "模型返回内容格式错误：JSON 顶层必须是对象。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        )

    return payload


def _strip_markdown_fence(content: str) -> str:
    stripped = content.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()

    return stripped


def _parse_blocks(payload: dict[str, Any]) -> list[TranslationBlock]:
    raw_blocks = payload.get("blocks", [])
    if not isinstance(raw_blocks, list):
        raise RuntimeError(
            "模型返回内容格式错误：字段 blocks 必须是列表。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        )

    blocks: list[TranslationBlock] = []
    for index, raw_block in enumerate(raw_blocks):
        if not isinstance(raw_block, dict):
            continue

        bbox = _parse_bbox(raw_block.get("bbox"))
        if bbox is None:
            continue

        blocks.append(
            TranslationBlock(
                id=str(raw_block.get("id") or f"openai-compatible-block-{index + 1}"),
                bbox=bbox,
                source_text=str(raw_block.get("source_text") or ""),
                translated_text=str(raw_block.get("translated_text") or ""),
                confidence=_parse_confidence(raw_block.get("confidence")),
            )
        )

    return blocks


def _parse_bbox(value: Any) -> list[int] | None:
    if not isinstance(value, list) or len(value) != 4:
        return None

    try:
        x, y, width, height = [int(round(float(item))) for item in value]
    except (TypeError, ValueError):
        return None

    return [
        max(0, x),
        max(0, y),
        max(1, width),
        max(1, height),
    ]


def _parse_confidence(value: Any) -> float:
    if value is None:
        return 1.0

    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 1.0

    return min(1.0, max(0.0, confidence))


def _format_openai_request_error(exc: Exception) -> RuntimeError:
    error_name = exc.__class__.__name__.lower()
    detail = str(exc).strip()
    detail_suffix = f"详情：{detail}" if detail else f"详情：{exc.__class__.__name__}"

    if isinstance(exc, TimeoutError) or "timeout" in error_name:
        return RuntimeError(
            "OpenAI 兼容翻译接口请求超时：模型或中转服务响应太慢。"
            "可以稍后重试，或截取更小区域。"
            f"{detail_suffix}"
        )

    if isinstance(exc, ConnectionError) or any(
        marker in error_name
        for marker in (
            "connection",
            "connect",
            "network",
            "requesterror",
        )
    ):
        return RuntimeError(
            "无法连接 OpenAI 兼容翻译接口：请检查 Base URL、网络连接，"
            "或本地反代服务是否启动。"
            f"{detail_suffix}"
        )

    if any(
        marker in error_name
        for marker in (
            "authentication",
            "permission",
            "ratelimit",
            "badrequest",
            "notfound",
            "apistatus",
        )
    ):
        return RuntimeError(
            "OpenAI 兼容翻译接口返回错误：请检查 API Key、模型名称、额度"
            "或中转站配置。"
            f"{detail_suffix}"
        )

    return RuntimeError(
        "OpenAI 兼容翻译接口调用失败：请检查 Base URL、API Key、模型名称"
        "和中转服务状态。"
        f"{detail_suffix}"
    )
