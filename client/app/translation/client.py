from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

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
class TranslationResult:
    request_id: str
    source_language: str
    target_language: str
    image_width: int
    image_height: int
    blocks: list[TranslationBlock]


@dataclass(frozen=True)
class BackendHealth:
    status: str
    app: str
    version: str
    provider: str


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
                "Translation request timed out after "
                f"{self._format_timeout_seconds()} seconds. The backend is connected, "
                "but the upstream model or API may be slow. Try a smaller screenshot "
                "region or wait and retry."
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Unable to reach translation backend at {self._backend_url}. "
                f"Start the backend and try again. Details: {exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"Translation request failed with status {response.status_code}: "
                f"{response.text}"
            )

        return _parse_translation_result(response.json())

    def get_backend_health(self) -> BackendHealth:
        try:
            response = self._http_client.get(
                f"{self._backend_url}/health",
                timeout=2.0,
            )
        except httpx.RequestError as exc:
            raise RuntimeError(
                "Unable to reach translation backend health endpoint at "
                f"{self._backend_url}/health. Start the backend and try again. "
                f"Details: {exc}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"Backend health check failed with status {response.status_code}: "
                f"{response.text}"
            )

        return _parse_backend_health(response.json())

    def _format_timeout_seconds(self) -> str:
        if self._timeout_seconds.is_integer():
            return str(int(self._timeout_seconds))
        return str(self._timeout_seconds)


def _parse_translation_result(payload: dict) -> TranslationResult:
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
    )


def _parse_backend_health(payload: dict) -> BackendHealth:
    return BackendHealth(
        status=str(payload["status"]),
        app=str(payload["app"]),
        version=str(payload["version"]),
        provider=str(payload["provider"]),
    )
