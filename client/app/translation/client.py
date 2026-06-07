from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from client.app.screenshot.capture import CapturedScreenshot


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


class ScreenshotTranslationClient(Protocol):
    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
    ) -> TranslationResult: ...


class TranslationApiClient:
    def __init__(
        self,
        backend_url: str,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._backend_url = backend_url.rstrip("/")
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
