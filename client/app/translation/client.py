from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from client.app.screenshot.capture import CapturedScreenshot


DEFAULT_TRANSLATION_TIMEOUT_SECONDS = 120.0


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
    error_type: str | None = None
    retry_count: int = 0
    retry_succeeded: bool = False
    zero_blocks: bool = False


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


class ScreenshotTranslationClient(Protocol):
    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
    ) -> TranslationResult: ...

    def get_backend_health(self) -> BackendHealth: ...


class TranslationApiClient:
    def __init__(
        self,
        backend_url: str,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = DEFAULT_TRANSLATION_TIMEOUT_SECONDS,
    ) -> None:
        self._backend_url = backend_url.rstrip("/")
        self._timeout_seconds = float(timeout_seconds)
        self._http_client = http_client or httpx.Client(timeout=timeout_seconds)

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
    ) -> TranslationResult:
        try:
            response = self._http_client.post(
                f"{self._backend_url}/v1/translate-image",
                files={
                    "image": (
                        "screenshot.png",
                        screenshot.png_bytes,
                        "image/png",
                    )
                },
                data={
                    "target_language": target_language,
                    "source_language": "auto",
                    "render_mode": "overlay",
                    "client_version": client_version,
                },
            )
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"翻译请求超过 {self._format_timeout_seconds()} 秒仍未完成。"
                "后端已经连接，但上游模型或 API 可能响应较慢。"
                "可以尝试截取更小的区域，或稍后重试。"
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

        return _parse_translation_result(payload)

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

    def _format_timeout_seconds(self) -> str:
        if self._timeout_seconds.is_integer():
            return str(int(self._timeout_seconds))
        return str(self._timeout_seconds)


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
        error_type=(
            None
            if value.get("error_type") is None
            else str(value.get("error_type"))
        ),
        retry_count=int(value.get("retry_count", 0)),
        retry_succeeded=bool(value.get("retry_succeeded", False)),
        zero_blocks=bool(value.get("zero_blocks", False)),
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
    )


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
            "保存后重启后端再重试。"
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


def _format_payload_error_field(exc: Exception) -> str:
    if isinstance(exc, KeyError):
        return str(exc).strip("'\"") or "未知字段"
    return exc.__class__.__name__
