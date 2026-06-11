from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Any, Protocol

import httpx

from client.app.screenshot.capture import CapturedScreenshot
from client.app.translation.image_optimizer import (
    TranslationUploadImage,
    prepare_translation_upload,
)


DEFAULT_TRANSLATION_TIMEOUT_SECONDS = 120.0
DEFAULT_OCR_TRANSLATION_TIMEOUT_SECONDS = 65.0


@dataclass(frozen=True)
class TranslationBlock:
    id: str
    bbox: list[int]
    source_text: str
    translated_text: str
    confidence: float


@dataclass(frozen=True)
class TranslationDiagnostics:
    provider: str
    model: str
    real_api: bool
    image_width: int
    image_height: int
    block_count: int
    parser_fallback_used: bool
    parser_mode: str
    translation_mode: str = "vision"
    error_type: str | None = None
    retry_count: int = 0
    retry_succeeded: bool = False
    zero_blocks: bool = False
    original_image_width: int | None = None
    original_image_height: int | None = None
    upload_image_width: int | None = None
    upload_image_height: int | None = None
    original_image_bytes: int | None = None
    upload_image_bytes: int | None = None
    image_optimized: bool = False
    image_optimization_error: str | None = None
    client_prepare_ms: int | None = None
    client_http_ms: int | None = None
    client_total_ms: int | None = None
    backend_total_ms: int | None = None
    model_call_ms: int | None = None
    parse_ms: int | None = None
    retry_model_call_ms: int | None = None
    ocr_ms: int | None = None
    text_translation_ms: int | None = None
    ocr_raw_block_count: int | None = None
    ocr_merged_block_count: int | None = None
    ocr_prompt_block_count: int | None = None


@dataclass(frozen=True)
class TranslationResult:
    request_id: str
    source_language: str
    target_language: str
    image_width: int
    image_height: int
    blocks: list[TranslationBlock]
    diagnostics: TranslationDiagnostics | None = None


@dataclass(frozen=True)
class BackendHealth:
    status: str
    app: str
    version: str
    provider: str
    real_api: bool = False
    provider_configured: bool = False
    openai_compatible_base_url: str = ""
    openai_compatible_model: str = ""
    openai_compatible_text_model: str = ""
    openai_compatible_effective_text_model: str = ""
    openai_compatible_text_timeout_seconds: float = 30.0
    openai_compatible_text_retry_enabled: bool = False


@dataclass(frozen=True)
class ProviderCheckResult:
    ok: bool
    provider: str
    real_api: bool
    base_url: str
    model: str
    elapsed_ms: int
    message: str
    error_type: str | None = None


class ScreenshotTranslationClient(Protocol):
    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
    ) -> TranslationResult: ...

    def get_backend_health(self) -> BackendHealth: ...

    def check_provider(self) -> ProviderCheckResult: ...

    def reload_backend_config(self) -> BackendHealth: ...


class TranslationApiClient:
    def __init__(
        self,
        backend_url: str,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = DEFAULT_TRANSLATION_TIMEOUT_SECONDS,
        ocr_timeout_seconds: float = DEFAULT_OCR_TRANSLATION_TIMEOUT_SECONDS,
    ) -> None:
        self._backend_url = backend_url.rstrip("/")
        self._timeout_seconds = float(timeout_seconds)
        self._ocr_timeout_seconds = float(ocr_timeout_seconds)
        self._http_client = http_client or httpx.Client(timeout=timeout_seconds)

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
    ) -> TranslationResult:
        total_started_at = time.perf_counter()
        upload_image = prepare_translation_upload(screenshot)
        http_started_at = time.perf_counter()
        request_timeout = self._timeout_for_translation_mode(translation_mode)
        try:
            response = self._http_client.post(
                f"{self._backend_url}/v1/translate-image",
                files={
                    "image": (
                        "screenshot.png",
                        upload_image.screenshot.png_bytes,
                        "image/png",
                    )
                },
                data={
                    "target_language": target_language,
                    "source_language": "auto",
                    "render_mode": "overlay",
                    "client_version": client_version,
                    "translation_mode": translation_mode,
                },
                timeout=request_timeout,
            )
            http_ms = _elapsed_ms(http_started_at)
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                self._format_translation_timeout_message(
                    translation_mode,
                    request_timeout,
                )
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(
                f"无法连接翻译后端 {self._backend_url}。"
                f"请先启动后端再重试。详情：{exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(_format_error_response(response))

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                "后端返回格式错误：翻译接口响应不是有效 JSON。"
                "请确认后端服务正在运行最新版本。"
            ) from exc

        result = _parse_translation_result(payload)
        return _finalize_client_translation_result(
            result,
            upload_image=upload_image,
            http_ms=http_ms,
            total_ms=_elapsed_ms(total_started_at),
        )

    def get_backend_health(self) -> BackendHealth:
        try:
            response = self._http_client.get(
                f"{self._backend_url}/health",
                timeout=2.0,
            )
        except httpx.RequestError as exc:
            raise RuntimeError(
                "无法连接后端健康检查接口 "
                f"{self._backend_url}/health。请先启动后端再重试。"
                f"详情：{exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"后端健康检查失败，状态码 {response.status_code}："
                f"{response.text}"
            )

        return _parse_backend_health(response.json())

    def check_provider(self) -> ProviderCheckResult:
        try:
            response = self._http_client.get(
                f"{self._backend_url}/health/provider-check",
                timeout=20.0,
            )
        except httpx.RequestError as exc:
            raise RuntimeError(
                "无法连接后端 API 自检接口 "
                f"{self._backend_url}/health/provider-check。"
                "请先启动后端再重试。"
                f"详情：{exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"后端 API 自检失败，状态码 {response.status_code}："
                f"{response.text}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                "后端 API 自检返回格式错误：响应不是有效 JSON。"
            ) from exc

        return _parse_provider_check_result(payload)

    def reload_backend_config(self) -> BackendHealth:
        try:
            response = self._http_client.post(
                f"{self._backend_url}/health/reload-config",
                timeout=5.0,
            )
        except httpx.RequestError as exc:
            raise RuntimeError(
                "无法连接后端配置重载接口 "
                f"{self._backend_url}/health/reload-config。"
                "请手动重启后端后再测试 API。"
                f"详情：{exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"后端配置重载失败，状态码 {response.status_code}："
                f"{_extract_error_detail(response)}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                "后端配置重载返回格式错误：响应不是有效 JSON。"
            ) from exc

        return _parse_backend_health(payload)

    def _timeout_for_translation_mode(self, translation_mode: str) -> float:
        if translation_mode == "ocr_text":
            return self._ocr_timeout_seconds
        return self._timeout_seconds

    def _format_translation_timeout_message(
        self,
        translation_mode: str,
        timeout_seconds: float,
    ) -> str:
        timeout_label = self._format_timeout_seconds(timeout_seconds)
        if translation_mode == "ocr_text":
            return (
                f"OCR 快速模式超过 {timeout_label} 秒仍未完成。"
                "后端已经连接，但可能慢在 OCR 识别、文本模型翻译或中转服务。"
                "可以取消当前任务、缩小截图区域，或在 API 配置里切换更快的文本翻译模型。"
            )

        return (
            f"翻译请求超过 {timeout_label} 秒仍未完成。"
            "后端已经连接，但上游模型或 API 可能响应较慢。"
            "可以尝试截取更小的区域，或稍后重试。"
        )

    @staticmethod
    def _format_timeout_seconds(timeout_seconds: float) -> str:
        value = float(timeout_seconds)
        if value.is_integer():
            return str(int(value))
        return str(value)


def _parse_translation_result(payload: dict) -> TranslationResult:
    try:
        return TranslationResult(
            request_id=str(payload["request_id"]),
            source_language=str(payload["source_language"]),
            target_language=str(payload["target_language"]),
            image_width=int(payload["image_width"]),
            image_height=int(payload["image_height"]),
            blocks=[
                TranslationBlock(
                    id=str(block["id"]),
                    bbox=[int(value) for value in block["bbox"]],
                    source_text=str(block["source_text"]),
                    translated_text=str(block["translated_text"]),
                    confidence=float(block["confidence"]),
                )
                for block in payload["blocks"]
            ],
            diagnostics=_parse_translation_diagnostics(payload.get("diagnostics")),
        )
    except (KeyError, TypeError, ValueError) as exc:
        field = _format_payload_error_field(exc)
        raise RuntimeError(
            f"后端返回格式错误：缺少或无法解析字段 {field}。"
            "请确认后端服务正在运行最新版本。"
        ) from exc


def _parse_translation_diagnostics(value: Any) -> TranslationDiagnostics | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise TypeError("diagnostics")

    return TranslationDiagnostics(
        provider=str(value["provider"]),
        model=str(value["model"]),
        real_api=bool(value["real_api"]),
        image_width=int(value["image_width"]),
        image_height=int(value["image_height"]),
        block_count=int(value["block_count"]),
        parser_fallback_used=bool(value["parser_fallback_used"]),
        parser_mode=str(value["parser_mode"]),
        translation_mode=str(value.get("translation_mode", "vision")),
        error_type=(
            None
            if value.get("error_type") is None
            else str(value.get("error_type"))
        ),
        retry_count=int(value.get("retry_count", 0)),
        retry_succeeded=bool(value.get("retry_succeeded", False)),
        zero_blocks=bool(value.get("zero_blocks", False)),
        original_image_width=_optional_int(value.get("original_image_width")),
        original_image_height=_optional_int(value.get("original_image_height")),
        upload_image_width=_optional_int(value.get("upload_image_width")),
        upload_image_height=_optional_int(value.get("upload_image_height")),
        original_image_bytes=_optional_int(value.get("original_image_bytes")),
        upload_image_bytes=_optional_int(value.get("upload_image_bytes")),
        image_optimized=bool(value.get("image_optimized", False)),
        image_optimization_error=(
            None
            if value.get("image_optimization_error") is None
            else str(value.get("image_optimization_error"))
        ),
        client_prepare_ms=_optional_int(value.get("client_prepare_ms")),
        client_http_ms=_optional_int(value.get("client_http_ms")),
        client_total_ms=_optional_int(value.get("client_total_ms")),
        backend_total_ms=_optional_int(value.get("backend_total_ms")),
        model_call_ms=_optional_int(value.get("model_call_ms")),
        parse_ms=_optional_int(value.get("parse_ms")),
        retry_model_call_ms=_optional_int(value.get("retry_model_call_ms")),
        ocr_ms=_optional_int(value.get("ocr_ms")),
        text_translation_ms=_optional_int(value.get("text_translation_ms")),
        ocr_raw_block_count=_optional_int(value.get("ocr_raw_block_count")),
        ocr_merged_block_count=_optional_int(value.get("ocr_merged_block_count")),
        ocr_prompt_block_count=_optional_int(value.get("ocr_prompt_block_count")),
    )


def _parse_backend_health(payload: dict) -> BackendHealth:
    return BackendHealth(
        status=str(payload["status"]),
        app=str(payload["app"]),
        version=str(payload["version"]),
        provider=str(payload["provider"]),
        real_api=bool(payload.get("real_api", False)),
        provider_configured=bool(payload.get("provider_configured", False)),
        openai_compatible_base_url=str(
            payload.get("openai_compatible_base_url") or ""
        ),
        openai_compatible_model=str(payload.get("openai_compatible_model") or ""),
        openai_compatible_text_model=str(
            payload.get("openai_compatible_text_model") or ""
        ),
        openai_compatible_effective_text_model=str(
            payload.get("openai_compatible_effective_text_model") or ""
        ),
        openai_compatible_text_timeout_seconds=float(
            payload.get("openai_compatible_text_timeout_seconds") or 30.0
        ),
        openai_compatible_text_retry_enabled=bool(
            payload.get("openai_compatible_text_retry_enabled", False)
        ),
    )


def _parse_provider_check_result(payload: dict) -> ProviderCheckResult:
    try:
        error_type = payload.get("error_type")
        return ProviderCheckResult(
            ok=bool(payload["ok"]),
            provider=str(payload["provider"]),
            real_api=bool(payload.get("real_api", False)),
            base_url=str(payload.get("base_url") or ""),
            model=str(payload.get("model") or ""),
            elapsed_ms=int(payload.get("elapsed_ms") or 0),
            message=str(payload.get("message") or ""),
            error_type=None if error_type is None else str(error_type),
        )
    except (KeyError, TypeError, ValueError) as exc:
        field = _format_payload_error_field(exc)
        raise RuntimeError(
            f"后端 API 自检返回格式错误：缺少或无法解析字段 {field}。"
        ) from exc


def _format_error_response(response: httpx.Response) -> str:
    detail = _extract_error_detail(response)
    normalized = _normalize_backend_error_detail(detail)
    if normalized is not None:
        return normalized
    return f"翻译请求失败，状态码 {response.status_code}：{detail}"


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        payload: Any = response.json()
    except ValueError:
        return response.text.strip() or response.reason_phrase

    if isinstance(payload, dict):
        detail = payload.get("detail")
        if isinstance(detail, str):
            return detail.strip()
        if detail is not None:
            return str(detail)
    return response.text.strip() or str(payload)


def _normalize_backend_error_detail(detail: str) -> str | None:
    lower_detail = detail.lower()
    if (
        "requires missing configuration" in lower_detail
        or "openai_compatible_base_url" in lower_detail
        or "openai_compatible_api_key" in lower_detail
        or "openai_compatible_model" in lower_detail
    ):
        return (
            "API 配置不完整：请在设置里填写 Base URL、API Key 和模型名称，"
            "保存后通常会自动重新加载配置；如果客户端提示重载失败，再重新运行 Start ScreenTrans.bat。"
            f"后端详情：{detail}"
        )

    if (
        "模型返回内容格式错误" in detail
        or "not valid json" in lower_detail
        or "message content" in lower_detail
        or "field 'blocks'" in lower_detail
    ):
        return (
            f"{detail}"
            "请检查当前模型是否支持图片理解和 JSON 输出，"
            "并确认中转站没有改写模型返回。"
        )

    if "请求超时" in detail or "timeout" in lower_detail or "timed out" in lower_detail:
        return (
            "模型无响应或接口超时：后端已连接，但模型或中转服务响应太慢。"
            "可以截取更小区域、稍后重试，或检查中转站状态。"
            f"后端详情：{detail}"
        )

    if "无法连接 openai 兼容翻译接口" in lower_detail or "connection" in lower_detail:
        return (
            "无法连接 OpenAI 兼容接口：请检查 Base URL、本地反代或中转站"
            "是否正在运行。"
            f"后端详情：{detail}"
        )

    return None


def _finalize_client_translation_result(
    result: TranslationResult,
    upload_image: TranslationUploadImage,
    http_ms: int,
    total_ms: int,
) -> TranslationResult:
    scaled_blocks = [
        replace(
            block,
            bbox=_scale_bbox_to_original_image(
                block.bbox,
                upload_image=upload_image,
            ),
        )
        for block in result.blocks
    ]
    diagnostics = _with_client_diagnostics(
        result.diagnostics,
        upload_image=upload_image,
        http_ms=http_ms,
        total_ms=total_ms,
        block_count=len(scaled_blocks),
    )
    return replace(
        result,
        image_width=upload_image.original_width,
        image_height=upload_image.original_height,
        blocks=scaled_blocks,
        diagnostics=diagnostics,
    )


def _scale_bbox_to_original_image(
    bbox: list[int],
    upload_image: TranslationUploadImage,
) -> list[int]:
    if (
        upload_image.upload_width == upload_image.original_width
        and upload_image.upload_height == upload_image.original_height
    ):
        return bbox

    scale_x = upload_image.original_width / max(1, upload_image.upload_width)
    scale_y = upload_image.original_height / max(1, upload_image.upload_height)
    x = max(0, round(bbox[0] * scale_x))
    y = max(0, round(bbox[1] * scale_y))
    width = max(1, round(bbox[2] * scale_x))
    height = max(1, round(bbox[3] * scale_y))
    if x + width > upload_image.original_width:
        width = max(1, upload_image.original_width - x)
    if y + height > upload_image.original_height:
        height = max(1, upload_image.original_height - y)
    return [x, y, width, height]


def _with_client_diagnostics(
    diagnostics: TranslationDiagnostics | None,
    upload_image: TranslationUploadImage,
    http_ms: int,
    total_ms: int,
    block_count: int,
) -> TranslationDiagnostics | None:
    if diagnostics is None:
        return None

    return replace(
        diagnostics,
        image_width=upload_image.original_width,
        image_height=upload_image.original_height,
        block_count=block_count,
        original_image_width=upload_image.original_width,
        original_image_height=upload_image.original_height,
        upload_image_width=upload_image.upload_width,
        upload_image_height=upload_image.upload_height,
        original_image_bytes=upload_image.original_bytes,
        upload_image_bytes=upload_image.upload_bytes,
        image_optimized=upload_image.image_optimized,
        image_optimization_error=upload_image.error,
        client_prepare_ms=upload_image.prepare_ms,
        client_http_ms=http_ms,
        client_total_ms=total_ms,
    )


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _elapsed_ms(started_at: float) -> int:
    return max(0, round((time.perf_counter() - started_at) * 1000))


def _format_payload_error_field(exc: Exception) -> str:
    if isinstance(exc, KeyError):
        return str(exc).strip("'\"") or "未知字段"
    return exc.__class__.__name__
