from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from server.app.schemas.translate import (
    TranslateImageResponse,
    TranslationBlock,
    TranslationDiagnostics,
)
from server.app.providers.ocr import OcrEngine, OcrTextBlock, WindowsOcrEngine
from server.app.services.image_validation import UploadedImage


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OpenAICompatibleProviderConfig:
    base_url: str
    api_key: str
    model: str
    text_model: str = ""
    text_timeout_seconds: float = 30.0
    text_retry_enabled: bool = False

    @property
    def effective_text_model(self) -> str:
        return self.text_model.strip() or self.model


@dataclass(frozen=True)
class JsonParseResult:
    payload: dict[str, Any]
    parser_mode: str
    parser_fallback_used: bool


@dataclass(frozen=True)
class OcrTranslationPlan:
    prompt_blocks: list[OcrTextBlock]
    aliases: dict[str, str]


class OpenAICompatibleTranslationProvider:
    def __init__(
        self,
        config: OpenAICompatibleProviderConfig,
        openai_client: Any | None = None,
        ocr_engine: OcrEngine | None = None,
    ) -> None:
        self._config = config
        self._client = openai_client
        self._ocr_engine = ocr_engine or WindowsOcrEngine()

    def translate_image(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
        translation_mode: str = "vision",
    ) -> TranslateImageResponse:
        normalized_mode = _normalize_translation_mode(translation_mode)
        if normalized_mode == "ocr_text":
            return self._translate_image_with_ocr_text(
                image=image,
                target_language=target_language,
                source_language=source_language,
            )

        return self._translate_image_with_vision(
            image=image,
            target_language=target_language,
            source_language=source_language,
        )

    def check_connection(self) -> dict[str, object]:
        started_at = time.perf_counter()
        try:
            response = self._create_text_completion(_build_provider_check_prompt())
            content = _extract_response_content(response)
            parse_result = _parse_json_content(content)
        except Exception as exc:
            return {
                "ok": False,
                "provider": "openai_compatible",
                "real_api": True,
                "base_url": self._config.base_url,
                "model": self._config.effective_text_model,
                "elapsed_ms": _elapsed_ms(started_at),
                "message": _sanitize_provider_check_message(
                    _format_provider_check_error(exc),
                    self._config,
                ),
                "error_type": _classify_provider_check_error(exc),
            }

        return {
            "ok": True,
            "provider": "openai_compatible",
            "real_api": True,
            "base_url": self._config.base_url,
            "model": self._config.effective_text_model,
            "elapsed_ms": _elapsed_ms(started_at),
            "message": "OpenAI 兼容接口测试通过。",
            "error_type": None,
            "parser_mode": parse_result.parser_mode,
        }

    def _translate_image_with_vision(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
    ) -> TranslateImageResponse:
        model_started_at = time.perf_counter()
        try:
            response = self._create_completion(
                image=image,
                prompt=_build_prompt(
                    target_language=target_language,
                    source_language=source_language,
                    image_width=image.width,
                    image_height=image.height,
                ),
            )
            model_call_ms = _elapsed_ms(model_started_at)
        except Exception as exc:
            model_call_ms = _elapsed_ms(model_started_at)
            error_type = _classify_openai_request_error(exc)
            formatted_error = _format_openai_request_error(exc)
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=0,
                parser_mode="request_error",
                parser_fallback_used=False,
                error_type=error_type,
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=False,
                model_call_ms=model_call_ms,
            )
            raise RuntimeError(
                _append_error_diagnostics(
                    str(formatted_error),
                    config=self._config,
                    image=image,
                    error_type=error_type,
                    retry_count=0,
                    final_failure=False,
                )
            ) from exc

        retry_count = 0
        retry_succeeded = False
        retry_model_call_ms: int | None = None
        parse_started_at = time.perf_counter()
        try:
            content = _extract_response_content(response)
            parse_result = _parse_json_content(content)
            blocks = _parse_blocks(parse_result.payload)
            parse_ms = _elapsed_ms(parse_started_at)
        except RuntimeError as first_exc:
            parse_ms = _elapsed_ms(parse_started_at)
            retry_count = 1
            retry_response, retry_model_call_ms = self._retry_response_format_error(
                image=image,
                target_language=target_language,
                source_language=source_language,
                first_error=first_exc,
            )
            retry_parse_started_at = time.perf_counter()
            try:
                content = _extract_response_content(retry_response)
                parse_result = _parse_json_content(content)
                blocks = _parse_blocks(parse_result.payload)
                parse_ms += _elapsed_ms(retry_parse_started_at)
                retry_succeeded = True
            except RuntimeError as second_exc:
                parse_ms += _elapsed_ms(retry_parse_started_at)
                error_type = _classify_response_format_error(second_exc)
                _log_translation_diagnostics(
                    config=self._config,
                    image=image,
                    block_count=0,
                    parser_mode="response_format_error",
                    parser_fallback_used=False,
                    error_type=error_type,
                    retry_count=retry_count,
                    retry_succeeded=False,
                    zero_blocks=False,
                    model_call_ms=model_call_ms,
                    parse_ms=parse_ms,
                    retry_model_call_ms=retry_model_call_ms,
                )
                raise RuntimeError(
                    _append_error_diagnostics(
                        str(second_exc),
                        config=self._config,
                        image=image,
                        error_type=error_type,
                        retry_count=retry_count,
                        final_failure=True,
                    )
                ) from second_exc

        diagnostics = TranslationDiagnostics(
            provider="openai_compatible",
            model=self._config.model,
            real_api=True,
            image_width=image.width,
            image_height=image.height,
            block_count=len(blocks),
            parser_fallback_used=parse_result.parser_fallback_used,
            parser_mode=parse_result.parser_mode,
            translation_mode="vision",
            error_type=None,
            retry_count=retry_count,
            retry_succeeded=retry_succeeded,
            zero_blocks=len(blocks) == 0,
            model_call_ms=model_call_ms,
            parse_ms=parse_ms,
            retry_model_call_ms=retry_model_call_ms,
        )
        _log_translation_diagnostics(
            config=self._config,
            image=image,
            block_count=len(blocks),
            parser_mode=parse_result.parser_mode,
            parser_fallback_used=parse_result.parser_fallback_used,
            error_type=None,
            retry_count=retry_count,
            retry_succeeded=retry_succeeded,
            zero_blocks=len(blocks) == 0,
            model_call_ms=model_call_ms,
            parse_ms=parse_ms,
            retry_model_call_ms=retry_model_call_ms,
        )

        return TranslateImageResponse(
            request_id=f"openai_compatible_{uuid4().hex}",
            source_language=source_language,
            target_language=target_language,
            image_width=image.width,
            image_height=image.height,
            blocks=blocks,
            diagnostics=diagnostics,
        )

    def _create_completion(self, image: UploadedImage, prompt: str) -> Any:
        return self._get_client().chat.completions.create(
            model=self._config.model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt,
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

    def _translate_image_with_ocr_text(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
    ) -> TranslateImageResponse:
        ocr_started_at = time.perf_counter()
        try:
            raw_ocr_blocks = self._ocr_engine.recognize(image)
            ocr_blocks = _prepare_ocr_blocks_for_translation(raw_ocr_blocks)
            ocr_ms = _elapsed_ms(ocr_started_at)
        except Exception as exc:
            ocr_ms = _elapsed_ms(ocr_started_at)
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=0,
                parser_mode="ocr_unavailable",
                parser_fallback_used=False,
                error_type="ocr_unavailable",
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=False,
                translation_mode="ocr_text",
                ocr_ms=ocr_ms,
            )
            raise RuntimeError(
                _append_error_diagnostics(
                    str(exc),
                    config=self._config,
                    image=image,
                    error_type="ocr_unavailable",
                    retry_count=0,
                    final_failure=True,
                    translation_mode="ocr_text",
                )
            ) from exc

        if not ocr_blocks:
            diagnostics = TranslationDiagnostics(
                provider="openai_compatible",
                model=self._config.model,
                real_api=True,
                image_width=image.width,
                image_height=image.height,
                block_count=0,
                parser_fallback_used=False,
                parser_mode="ocr_no_text",
                translation_mode="ocr_text",
                error_type=None,
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=True,
                model_call_ms=0,
                parse_ms=0,
                retry_model_call_ms=None,
                ocr_ms=ocr_ms,
                text_translation_ms=0,
                ocr_raw_block_count=len(raw_ocr_blocks),
                ocr_merged_block_count=len(ocr_blocks),
                ocr_prompt_block_count=0,
            )
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=0,
                parser_mode="ocr_no_text",
                parser_fallback_used=False,
                error_type=None,
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=True,
                translation_mode="ocr_text",
                ocr_ms=ocr_ms,
                text_translation_ms=0,
            )
            return TranslateImageResponse(
                request_id=f"openai_compatible_{uuid4().hex}",
                source_language=source_language,
                target_language=target_language,
                image_width=image.width,
                image_height=image.height,
                blocks=[],
                diagnostics=diagnostics,
            )

        translation_plan = _build_ocr_translation_plan(ocr_blocks)
        model_started_at = time.perf_counter()
        try:
            response = self._create_text_completion(
                _build_text_translation_prompt(
                    ocr_blocks=translation_plan.prompt_blocks,
                    target_language=target_language,
                    source_language=source_language,
                )
            )
            model_call_ms = _elapsed_ms(model_started_at)
        except Exception as exc:
            model_call_ms = _elapsed_ms(model_started_at)
            error_type = _classify_openai_request_error(exc)
            formatted_error = _format_openai_request_error(exc)
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=len(ocr_blocks),
                parser_mode="ocr_text_request_error",
                parser_fallback_used=False,
                error_type=error_type,
                retry_count=0,
                retry_succeeded=False,
                zero_blocks=False,
                translation_mode="ocr_text",
                model_call_ms=model_call_ms,
                ocr_ms=ocr_ms,
                text_translation_ms=model_call_ms,
            )
            raise RuntimeError(
                _append_error_diagnostics(
                    str(formatted_error),
                    config=self._config,
                    image=image,
                    error_type=error_type,
                    retry_count=0,
                    final_failure=False,
                    translation_mode="ocr_text",
                )
            ) from exc

        retry_count = 0
        retry_succeeded = False
        retry_model_call_ms: int | None = None
        parse_started_at = time.perf_counter()
        try:
            content = _extract_response_content(response)
            parse_result = _parse_json_content(content)
            translated_blocks = _build_blocks_from_ocr_translations(
                ocr_blocks,
                _expand_ocr_translation_aliases(
                    _parse_text_translations(parse_result.payload),
                    translation_plan.aliases,
                ),
            )
            parse_ms = _elapsed_ms(parse_started_at)
        except RuntimeError as first_exc:
            parse_ms = _elapsed_ms(parse_started_at)
            if not self._config.text_retry_enabled:
                error_type = _classify_response_format_error(first_exc)
                _log_translation_diagnostics(
                    config=self._config,
                    image=image,
                    block_count=len(ocr_blocks),
                    parser_mode="ocr_text_response_format_error",
                    parser_fallback_used=False,
                    error_type=error_type,
                    retry_count=0,
                    retry_succeeded=False,
                    zero_blocks=False,
                    translation_mode="ocr_text",
                    model_call_ms=model_call_ms,
                    parse_ms=parse_ms,
                    retry_model_call_ms=None,
                    ocr_ms=ocr_ms,
                    text_translation_ms=model_call_ms,
                )
                raise RuntimeError(
                    _append_error_diagnostics(
                        str(first_exc),
                        config=self._config,
                        image=image,
                        error_type=error_type,
                        retry_count=0,
                        final_failure=True,
                        translation_mode="ocr_text",
                    )
                ) from first_exc

            retry_count = 1
            retry_response, retry_model_call_ms = (
                self._retry_text_response_format_error(
                    image=image,
                    ocr_blocks=translation_plan.prompt_blocks,
                    target_language=target_language,
                    source_language=source_language,
                    first_error=first_exc,
                )
            )
            retry_parse_started_at = time.perf_counter()
            try:
                content = _extract_response_content(retry_response)
                parse_result = _parse_json_content(content)
                translated_blocks = _build_blocks_from_ocr_translations(
                    ocr_blocks,
                    _expand_ocr_translation_aliases(
                        _parse_text_translations(parse_result.payload),
                        translation_plan.aliases,
                    ),
                )
                parse_ms += _elapsed_ms(retry_parse_started_at)
                retry_succeeded = True
            except RuntimeError as second_exc:
                parse_ms += _elapsed_ms(retry_parse_started_at)
                error_type = _classify_response_format_error(second_exc)
                text_translation_ms = model_call_ms + (retry_model_call_ms or 0)
                _log_translation_diagnostics(
                    config=self._config,
                    image=image,
                    block_count=len(ocr_blocks),
                    parser_mode="ocr_text_response_format_error",
                    parser_fallback_used=False,
                    error_type=error_type,
                    retry_count=retry_count,
                    retry_succeeded=False,
                    zero_blocks=False,
                    translation_mode="ocr_text",
                    model_call_ms=model_call_ms,
                    parse_ms=parse_ms,
                    retry_model_call_ms=retry_model_call_ms,
                    ocr_ms=ocr_ms,
                    text_translation_ms=text_translation_ms,
                )
                raise RuntimeError(
                    _append_error_diagnostics(
                        str(second_exc),
                        config=self._config,
                        image=image,
                        error_type=error_type,
                        retry_count=retry_count,
                        final_failure=True,
                        translation_mode="ocr_text",
                    )
                ) from second_exc

        text_translation_ms = model_call_ms + (retry_model_call_ms or 0)
        diagnostics = TranslationDiagnostics(
            provider="openai_compatible",
            model=self._config.effective_text_model,
            real_api=True,
            image_width=image.width,
            image_height=image.height,
            block_count=len(translated_blocks),
            parser_fallback_used=parse_result.parser_fallback_used,
            parser_mode=f"ocr_text_{parse_result.parser_mode}",
            translation_mode="ocr_text",
            error_type=None,
            retry_count=retry_count,
            retry_succeeded=retry_succeeded,
            zero_blocks=len(translated_blocks) == 0,
            model_call_ms=model_call_ms,
            parse_ms=parse_ms,
            retry_model_call_ms=retry_model_call_ms,
            ocr_ms=ocr_ms,
            text_translation_ms=text_translation_ms,
            ocr_raw_block_count=len(raw_ocr_blocks),
            ocr_merged_block_count=len(ocr_blocks),
            ocr_prompt_block_count=len(translation_plan.prompt_blocks),
        )
        _log_translation_diagnostics(
            config=self._config,
            image=image,
            block_count=len(translated_blocks),
            parser_mode=diagnostics.parser_mode,
            parser_fallback_used=parse_result.parser_fallback_used,
            error_type=None,
            retry_count=retry_count,
            retry_succeeded=retry_succeeded,
            zero_blocks=len(translated_blocks) == 0,
            translation_mode="ocr_text",
            model_call_ms=model_call_ms,
            parse_ms=parse_ms,
            retry_model_call_ms=retry_model_call_ms,
            ocr_ms=ocr_ms,
            text_translation_ms=text_translation_ms,
        )

        return TranslateImageResponse(
            request_id=f"openai_compatible_{uuid4().hex}",
            source_language=source_language,
            target_language=target_language,
            image_width=image.width,
            image_height=image.height,
            blocks=translated_blocks,
            diagnostics=diagnostics,
        )

    def _create_text_completion(self, prompt: str) -> Any:
        return self._get_client().chat.completions.create(
            model=self._config.effective_text_model,
            temperature=0,
            response_format={"type": "json_object"},
            timeout=self._config.text_timeout_seconds,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
        )

    def _retry_response_format_error(
        self,
        image: UploadedImage,
        target_language: str,
        source_language: str,
        first_error: RuntimeError,
    ) -> tuple[Any, int]:
        retry_started_at = time.perf_counter()
        try:
            response = self._create_completion(
                image=image,
                prompt=_build_retry_prompt(
                    target_language=target_language,
                    source_language=source_language,
                    image_width=image.width,
                    image_height=image.height,
                    first_error=first_error,
                ),
            )
            return response, _elapsed_ms(retry_started_at)
        except Exception as exc:
            retry_model_call_ms = _elapsed_ms(retry_started_at)
            error_type = _classify_openai_request_error(exc)
            formatted_error = _format_openai_request_error(exc)
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=0,
                parser_mode="retry_request_error",
                parser_fallback_used=False,
                error_type=error_type,
                retry_count=1,
                retry_succeeded=False,
                zero_blocks=False,
                retry_model_call_ms=retry_model_call_ms,
            )
            raise RuntimeError(
                _append_error_diagnostics(
                    str(formatted_error),
                    config=self._config,
                    image=image,
                    error_type=error_type,
                    retry_count=1,
                    final_failure=True,
                )
            ) from exc

    def _retry_text_response_format_error(
        self,
        image: UploadedImage,
        ocr_blocks: list[OcrTextBlock],
        target_language: str,
        source_language: str,
        first_error: RuntimeError,
    ) -> tuple[Any, int]:
        retry_started_at = time.perf_counter()
        try:
            response = self._create_text_completion(
                _build_text_translation_retry_prompt(
                    ocr_blocks=ocr_blocks,
                    target_language=target_language,
                    source_language=source_language,
                    first_error=first_error,
                )
            )
            return response, _elapsed_ms(retry_started_at)
        except Exception as exc:
            retry_model_call_ms = _elapsed_ms(retry_started_at)
            error_type = _classify_openai_request_error(exc)
            formatted_error = _format_openai_request_error(exc)
            _log_translation_diagnostics(
                config=self._config,
                image=image,
                block_count=len(ocr_blocks),
                parser_mode="ocr_text_retry_request_error",
                parser_fallback_used=False,
                error_type=error_type,
                retry_count=1,
                retry_succeeded=False,
                zero_blocks=False,
                translation_mode="ocr_text",
                retry_model_call_ms=retry_model_call_ms,
                text_translation_ms=retry_model_call_ms,
            )
            raise RuntimeError(
                _append_error_diagnostics(
                    str(formatted_error),
                    config=self._config,
                    image=image,
                    error_type=error_type,
                    retry_count=1,
                    final_failure=True,
                    translation_mode="ocr_text",
                )
            ) from exc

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
        "You are an OCR and translation engine for ScreenTrans, a screenshot "
        "translation overlay tool. Detect all readable text regions in the "
        "image and translate each region naturally for the target language. "
        "Return strict JSON only. Do not return Markdown, code fences, prose, "
        "comments, explanations, or any text outside the JSON object. "
        f"target language: {target_language}. "
        f"source language: {source_language}. "
        f"image_width={image_width}. image_height={image_height}. "
        "Use pixel coordinates relative to the uploaded image. Each detected "
        "text block must include bbox, source_text, translated_text, and "
        "confidence. bbox must be [x,y,width,height] with integer pixel values "
        "inside the image, where width and height are positive. source_text "
        "must preserve the original text exactly enough for review. "
        "translated_text must contain only the translated text for that block, "
        "with no labels or quotes added. confidence must be a number from 0 "
        "to 1. Return exactly this JSON shape: "
        '{"blocks":[{"bbox":[x,y,width,height],"source_text":"...",'
        '"translated_text":"...","confidence":0.0}]}. '
        "If no readable text is found, return exactly {\"blocks\":[]}."
    )


def _build_retry_prompt(
    target_language: str,
    source_language: str,
    image_width: int,
    image_height: int,
    first_error: RuntimeError,
) -> str:
    return (
        "Retry after invalid model response. The previous response could not "
        f"be parsed by ScreenTrans: {_format_retry_error(first_error)} "
        "You must now return strict JSON only, with no Markdown, no code "
        "fences, no prose, and no text outside the JSON object. "
        "Return exactly one JSON object with this shape: "
        '{"blocks":[{"bbox":[x,y,width,height],"source_text":"...",'
        '"translated_text":"...","confidence":0.0}]}. '
        "Every block must include bbox, source_text, translated_text, and "
        "confidence. bbox must be four positive image-relative pixel values. "
        "If no readable text is found, return exactly {\"blocks\":[]}. "
        f"target language: {target_language}. "
        f"source language: {source_language}. "
        f"image_width={image_width}. image_height={image_height}."
    )


def _build_text_translation_prompt(
    ocr_blocks: list[OcrTextBlock],
    target_language: str,
    source_language: str,
) -> str:
    return (
        "ScreenTrans OCR fast mode. Translate each source_text. "
        "Return strict JSON only, no Markdown. "
        'Schema: {"translations":[{"id":"...","translated_text":"..."}]}. '
        f"Target={target_language}. Source={source_language}. Input="
        f"{_serialize_ocr_blocks_for_prompt(ocr_blocks)}"
    )


def _build_text_translation_retry_prompt(
    ocr_blocks: list[OcrTextBlock],
    target_language: str,
    source_language: str,
    first_error: RuntimeError,
) -> str:
    return (
        "Fix invalid JSON for ScreenTrans OCR fast mode. "
        f"Previous parse error: {_format_retry_error(first_error)} "
        'Return only {"translations":[{"id":"...","translated_text":"..."}]}. '
        f"Target={target_language}. Source={source_language}. Input="
        f"{_serialize_ocr_blocks_for_prompt(ocr_blocks)}"
    )


def _build_provider_check_prompt() -> str:
    return (
        "ScreenTrans provider check. Return strict JSON only, no Markdown. "
        'Schema: {"ok":true}.'
    )


def _serialize_ocr_blocks_for_prompt(ocr_blocks: list[OcrTextBlock]) -> str:
    return json.dumps(
        [
            {
                "id": block.id,
                "source_text": block.text,
            }
            for block in ocr_blocks
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _prepare_ocr_blocks_for_translation(
    ocr_blocks: list[OcrTextBlock],
) -> list[OcrTextBlock]:
    normalized_blocks = [
        normalized
        for index, block in enumerate(ocr_blocks)
        if (normalized := _normalize_ocr_block(block, index)) is not None
    ]
    normalized_blocks.sort(key=lambda block: (block.bbox[1], block.bbox[0]))

    merged_blocks: list[OcrTextBlock] = []
    for block in normalized_blocks:
        if merged_blocks and _can_merge_ocr_blocks(merged_blocks[-1], block):
            merged_blocks[-1] = _merge_ocr_blocks(merged_blocks[-1], block)
        else:
            merged_blocks.append(block)

    return merged_blocks


def _normalize_ocr_block(block: OcrTextBlock, index: int) -> OcrTextBlock | None:
    text = " ".join(str(block.text or "").split())
    if not text:
        return None

    bbox = _parse_bbox(block.bbox)
    if bbox is None:
        return None

    return OcrTextBlock(
        id=block.id or f"ocr-block-{index + 1}",
        bbox=bbox,
        text=text,
        confidence=block.confidence,
    )


def _can_merge_ocr_blocks(first: OcrTextBlock, second: OcrTextBlock) -> bool:
    first_text_key = _normalize_ocr_text_for_translation(first.text)
    second_text_key = _normalize_ocr_text_for_translation(second.text)
    if first_text_key == second_text_key:
        return False
    if first_text_key in second_text_key or second_text_key in first_text_key:
        return False

    first_x, first_y, first_width, first_height = first.bbox
    second_x, second_y, second_width, second_height = second.bbox
    first_right = first_x + first_width
    first_bottom = first_y + first_height
    second_right = second_x + second_width
    line_height = max(first_height, second_height)
    vertical_gap = second_y - first_bottom
    if vertical_gap < -max(4, line_height * 0.35):
        return False
    if vertical_gap > max(10, line_height * 0.9):
        return False

    overlap = max(0, min(first_right, second_right) - max(first_x, second_x))
    overlap_ratio = overlap / max(1, min(first_width, second_width))
    left_aligned = abs(first_x - second_x) <= max(18, line_height * 1.5)
    right_aligned = abs(first_right - second_right) <= max(24, line_height * 2)
    same_column = overlap_ratio >= 0.45 or (left_aligned and overlap_ratio >= 0.2)
    similarly_wide = max(first_width, second_width) / max(1, min(first_width, second_width)) <= 3.5
    return same_column and (similarly_wide or left_aligned or right_aligned)


def _merge_ocr_blocks(first: OcrTextBlock, second: OcrTextBlock) -> OcrTextBlock:
    first_x, first_y, first_width, first_height = first.bbox
    second_x, second_y, second_width, second_height = second.bbox
    left = min(first_x, second_x)
    top = min(first_y, second_y)
    right = max(first_x + first_width, second_x + second_width)
    bottom = max(first_y + first_height, second_y + second_height)
    return OcrTextBlock(
        id=first.id,
        bbox=[left, top, max(1, right - left), max(1, bottom - top)],
        text=f"{first.text}\n{second.text}",
        confidence=min(first.confidence, second.confidence),
    )


def _build_ocr_translation_plan(ocr_blocks: list[OcrTextBlock]) -> OcrTranslationPlan:
    seen: dict[str, str] = {}
    prompt_blocks: list[OcrTextBlock] = []
    aliases: dict[str, str] = {}
    for block in ocr_blocks:
        key = _normalize_ocr_text_for_translation(block.text)
        if not key:
            continue

        representative_id = seen.get(key)
        if representative_id is None:
            representative_id = block.id
            seen[key] = representative_id
            prompt_blocks.append(block)

        aliases[block.id] = representative_id

    return OcrTranslationPlan(prompt_blocks=prompt_blocks, aliases=aliases)


def _normalize_ocr_text_for_translation(text: str) -> str:
    return " ".join(text.strip().split()).casefold()


def _expand_ocr_translation_aliases(
    translations: dict[str, str],
    aliases: dict[str, str],
) -> dict[str, str]:
    expanded: dict[str, str] = {}
    for original_id, representative_id in aliases.items():
        if representative_id in translations:
            expanded[original_id] = translations[representative_id]
    return expanded


def _format_retry_error(exc: RuntimeError) -> str:
    message = str(exc).strip()
    if not message:
        return exc.__class__.__name__
    return message[:300]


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


def _parse_json_content(content: str) -> JsonParseResult:
    payload: dict[str, Any] | None = None
    parser_mode = "strict_json"
    parser_fallback_used = False
    root_type_error = False
    json_error: json.JSONDecodeError | None = None
    for mode, candidate in _json_content_candidates(content):
        try:
            parsed = json.loads(candidate)
            if not isinstance(parsed, dict):
                root_type_error = True
                parser_mode = mode
                parser_fallback_used = mode != "strict_json"
                break
            payload = parsed
            parser_mode = mode
            parser_fallback_used = mode != "strict_json"
            break
        except json.JSONDecodeError as exc:
            json_error = exc

    if root_type_error:
        raise RuntimeError(
            "模型返回内容格式错误：JSON 顶层必须是对象。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        )

    if payload is None:
        raise RuntimeError(
            "模型返回内容格式错误：不是有效 JSON。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        ) from json_error

    return JsonParseResult(
        payload=payload,
        parser_mode=parser_mode,
        parser_fallback_used=parser_fallback_used,
    )


def _json_content_candidates(content: str) -> list[tuple[str, str]]:
    candidates = [
        ("strict_json", content.strip()),
        ("markdown_fence", _strip_markdown_fence(content)),
        ("markdown_fence", _extract_first_markdown_fence(content)),
        ("json_object_extract", _extract_first_json_object(content)),
    ]
    cleaned: list[tuple[str, str]] = []
    seen: set[str] = set()
    for mode, candidate in candidates:
        if candidate is None:
            continue
        stripped = candidate.strip()
        if stripped and stripped not in seen:
            cleaned.append((mode, stripped))
            seen.add(stripped)
    return cleaned


def _strip_markdown_fence(content: str) -> str:
    stripped = content.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()

    return stripped


def _extract_first_markdown_fence(content: str) -> str | None:
    start = content.find("```")
    if start < 0:
        return None

    line_start = content.find("\n", start)
    if line_start < 0:
        return None

    end = content.find("```", line_start + 1)
    if end < 0:
        return None

    return content[line_start + 1 : end].strip()


def _extract_first_json_object(content: str) -> str | None:
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end <= start:
        return None
    return content[start : end + 1]


def _parse_blocks(payload: dict[str, Any]) -> list[TranslationBlock]:
    raw_blocks = payload.get("blocks")
    if not isinstance(raw_blocks, list):
        raise RuntimeError(
            "模型返回内容格式错误：字段 blocks 必须是列表。"
            "请检查当前模型是否支持图片理解和 JSON 输出。"
        )

    blocks: list[TranslationBlock] = []
    for index, raw_block in enumerate(raw_blocks):
        if not isinstance(raw_block, dict):
            raise _format_response_field_error(
                f"blocks[{index}]",
                "必须是对象。",
            )

        bbox = _parse_bbox(raw_block.get("bbox"))
        if bbox is None:
            raise _format_response_field_error(
                f"blocks[{index}].bbox",
                "必须是 [x,y,width,height] 四个数字，且 width/height 必须大于 0。",
            )

        blocks.append(
            TranslationBlock(
                id=str(raw_block.get("id") or f"openai-compatible-block-{index + 1}"),
                bbox=bbox,
                source_text=_parse_required_text_field(
                    raw_block,
                    "source_text",
                    f"blocks[{index}].source_text",
                ),
                translated_text=_parse_required_text_field(
                    raw_block,
                    "translated_text",
                    f"blocks[{index}].translated_text",
                ),
                confidence=_parse_confidence(raw_block.get("confidence")),
            )
        )

    return blocks


def _parse_text_translations(payload: dict[str, Any]) -> dict[str, str]:
    raw_translations = payload.get("translations")
    if raw_translations is None:
        raw_translations = payload.get("blocks")
    if not isinstance(raw_translations, list):
        raise RuntimeError(
            "模型返回内容格式错误：字段 translations 必须是列表。"
            "请检查当前模型是否支持严格 JSON 输出。"
        )

    translations: dict[str, str] = {}
    for index, raw_item in enumerate(raw_translations):
        if not isinstance(raw_item, dict):
            raise _format_response_field_error(
                f"translations[{index}]",
                "必须是对象。",
            )

        raw_id = raw_item.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            raise _format_response_field_error(
                f"translations[{index}].id",
                "必须是非空字符串。",
            )

        translations[raw_id.strip()] = _parse_required_text_field(
            raw_item,
            "translated_text",
            f"translations[{index}].translated_text",
        )

    return translations


def _build_blocks_from_ocr_translations(
    ocr_blocks: list[OcrTextBlock],
    translations: dict[str, str],
) -> list[TranslationBlock]:
    blocks: list[TranslationBlock] = []
    for index, ocr_block in enumerate(ocr_blocks):
        if ocr_block.id not in translations:
            raise _format_response_field_error(
                f"translations.{ocr_block.id}",
                "缺少对应译文。",
            )

        blocks.append(
            TranslationBlock(
                id=ocr_block.id or f"ocr-block-{index + 1}",
                bbox=ocr_block.bbox,
                source_text=ocr_block.text,
                translated_text=translations[ocr_block.id],
                confidence=ocr_block.confidence,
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

    if width <= 0 or height <= 0:
        return None

    return [
        max(0, x),
        max(0, y),
        width,
        height,
    ]


def _parse_required_text_field(
    raw_block: dict[str, Any],
    field_name: str,
    field_path: str,
) -> str:
    value = raw_block.get(field_name)
    if not isinstance(value, str):
        raise _format_response_field_error(field_path, "必须是字符串。")
    return value


def _parse_confidence(value: Any) -> float:
    if value is None:
        return 1.0

    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 1.0

    return min(1.0, max(0.0, confidence))


def _format_response_field_error(field_path: str, detail: str) -> RuntimeError:
    return RuntimeError(
        f"模型返回内容格式错误：字段 {field_path} {detail}"
        "请检查当前模型是否支持图片理解和严格 JSON 输出。"
    )


def _log_translation_diagnostics(
    config: OpenAICompatibleProviderConfig,
    image: UploadedImage,
    block_count: int,
    parser_mode: str,
    parser_fallback_used: bool,
    error_type: str | None,
    retry_count: int,
    retry_succeeded: bool,
    zero_blocks: bool,
    translation_mode: str = "vision",
    model_call_ms: int | None = None,
    parse_ms: int | None = None,
    retry_model_call_ms: int | None = None,
    ocr_ms: int | None = None,
    text_translation_ms: int | None = None,
) -> None:
    logger.info(
        "OpenAI-compatible translation diagnostics: provider=%s model=%s "
        "mode=%s image=%sx%s block_count=%s parser_mode=%s parser_fallback=%s "
        "retry_count=%s retry_succeeded=%s zero_blocks=%s "
        "ocr_ms=%s model_call_ms=%s text_translation_ms=%s parse_ms=%s "
        "retry_model_call_ms=%s error_type=%s",
        "openai_compatible",
        _diagnostic_model_name(config, translation_mode),
        translation_mode,
        image.width,
        image.height,
        block_count,
        parser_mode,
        parser_fallback_used,
        retry_count,
        retry_succeeded,
        zero_blocks,
        ocr_ms,
        model_call_ms,
        text_translation_ms,
        parse_ms,
        retry_model_call_ms,
        error_type or "none",
    )


def _append_error_diagnostics(
    message: str,
    config: OpenAICompatibleProviderConfig,
    image: UploadedImage,
    error_type: str,
    retry_count: int,
    final_failure: bool,
    translation_mode: str = "vision",
) -> str:
    retry_suffix = ""
    if retry_count > 0:
        final_text = "最终失败" if final_failure else "最终未完成"
        retry_suffix = f"已重试 {retry_count} 次，{final_text}。"
    return (
        f"{message}"
        "诊断：provider=openai_compatible，"
        f"模式={translation_mode}，"
        f"model={_diagnostic_model_name(config, translation_mode)}，真实 API=是，"
        f"图片={image.width} x {image.height}，"
        f"错误类型：{error_type}。"
        f"{retry_suffix}"
    )


def _elapsed_ms(started_at: float) -> int:
    return max(0, round((time.perf_counter() - started_at) * 1000))


def _diagnostic_model_name(
    config: OpenAICompatibleProviderConfig,
    translation_mode: str,
) -> str:
    if translation_mode == "ocr_text":
        return config.effective_text_model
    return config.model


def _normalize_translation_mode(translation_mode: str) -> str:
    normalized = translation_mode.strip().lower()
    if normalized == "ocr_text":
        return "ocr_text"
    return "vision"


def _classify_response_format_error(exc: RuntimeError) -> str:
    message = str(exc)
    if "不是有效 JSON" in message:
        return "invalid_json"
    if "message content" in message or "没有返回可读取" in message:
        return "missing_message_content"
    if "JSON 顶层必须是对象" in message:
        return "invalid_json_root"
    return "invalid_block_field"


def _classify_openai_request_error(exc: Exception) -> str:
    error_name = exc.__class__.__name__.lower()
    if isinstance(exc, TimeoutError) or "timeout" in error_name:
        return "timeout"
    if isinstance(exc, ConnectionError) or any(
        marker in error_name
        for marker in (
            "connection",
            "connect",
            "network",
            "requesterror",
        )
    ):
        return "connection"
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
        return "api_error"
    return "request_error"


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


def _classify_provider_check_error(exc: Exception) -> str:
    if isinstance(exc, RuntimeError):
        return _classify_response_format_error(exc)
    return _classify_openai_request_error(exc)


def _format_provider_check_error(exc: Exception) -> str:
    if isinstance(exc, RuntimeError):
        return str(exc)
    return str(_format_openai_request_error(exc))


def _sanitize_provider_check_message(
    message: str,
    config: OpenAICompatibleProviderConfig,
) -> str:
    sanitized = message
    if config.api_key:
        sanitized = sanitized.replace(config.api_key, "[已隐藏]")
    return sanitized
