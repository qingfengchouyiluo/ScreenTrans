from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

from server.app.services.image_validation import UploadedImage

OCR_TIMEOUT_SECONDS = 20.0


@dataclass(frozen=True)
class OcrTextBlock:
    id: str
    bbox: list[int]
    text: str
    confidence: float = 1.0


class OcrEngine(Protocol):
    def recognize(self, image: UploadedImage) -> list[OcrTextBlock]: ...


class WindowsOcrEngine:
    def recognize(self, image: UploadedImage) -> list[OcrTextBlock]:
        try:
            import winrt.windows.media.ocr  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "OCR 快速模式不可用：当前后端缺少 Windows OCR 运行库。"
                "请先安装/更新后端依赖，或在设置里切回视觉模型模式。"
            ) from exc

        return _run_async_in_safe_thread(
            lambda: _recognize_with_windows_ocr(image),
            timeout_seconds=OCR_TIMEOUT_SECONDS,
        )


async def _recognize_with_windows_ocr(image: UploadedImage) -> list[OcrTextBlock]:
    from winrt.windows.graphics.imaging import (
        BitmapDecoder,
        BitmapPixelFormat,
        SoftwareBitmap,
    )
    from winrt.windows.media.ocr import OcrEngine as WinOcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = WinOcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError(
            "OCR 快速模式不可用：Windows OCR 没有可用语言包。"
            "请在 Windows 语言设置中安装需要识别的语言包，或切回视觉模型模式。"
        )

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream.get_output_stream_at(0))
    writer.write_bytes(image.content)
    await writer.store_async()
    await writer.flush_async()
    writer.detach_stream()
    stream.seek(0)

    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    if bitmap.bitmap_pixel_format != BitmapPixelFormat.BGRA8:
        bitmap = SoftwareBitmap.convert(bitmap, BitmapPixelFormat.BGRA8)

    result = await engine.recognize_async(bitmap)
    return _windows_ocr_result_to_blocks(result)


def _windows_ocr_result_to_blocks(result: object) -> list[OcrTextBlock]:
    blocks: list[OcrTextBlock] = []
    for index, line in enumerate(getattr(result, "lines", []) or []):
        text = str(getattr(line, "text", "") or "").strip()
        if not text:
            continue

        bbox = _union_word_bounding_rects(getattr(line, "words", []) or [])
        if bbox is None:
            continue

        blocks.append(
            OcrTextBlock(
                id=f"ocr-block-{index + 1}",
                bbox=bbox,
                text=text,
                confidence=0.9,
            )
        )
    return blocks


def _union_word_bounding_rects(words: object) -> list[int] | None:
    rects = [
        getattr(word, "bounding_rect", None)
        for word in words
        if getattr(word, "bounding_rect", None) is not None
    ]
    if not rects:
        return None

    left = min(float(rect.x) for rect in rects)
    top = min(float(rect.y) for rect in rects)
    right = max(float(rect.x) + float(rect.width) for rect in rects)
    bottom = max(float(rect.y) + float(rect.height) for rect in rects)
    return [
        max(0, round(left)),
        max(0, round(top)),
        max(1, round(right - left)),
        max(1, round(bottom - top)),
    ]


T = TypeVar("T")


def _run_async_in_safe_thread(
    factory: Callable[[], object],
    timeout_seconds: float,
) -> T:
    result: list[T] = []
    error: list[BaseException] = []

    def run() -> None:
        try:
            result.append(asyncio.run(factory()))  # type: ignore[arg-type]
        except BaseException as exc:
            error.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout_seconds)
    if thread.is_alive():
        raise RuntimeError(
            "OCR 快速模式超时：Windows OCR 在 20 秒内没有返回结果。"
            "可以重新框选更小区域，或切回视觉模型模式。"
        )
    if error:
        raise error[0]
    return result[0]
