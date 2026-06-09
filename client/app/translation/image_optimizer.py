from __future__ import annotations

import math
import time
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from client.app.screenshot.capture import CapturedScreenshot


MAX_TRANSLATION_UPLOAD_LONG_EDGE = 1600
MAX_TRANSLATION_UPLOAD_PIXELS = 1_600_000


@dataclass(frozen=True)
class TranslationUploadImage:
    screenshot: CapturedScreenshot
    original_width: int
    original_height: int
    upload_width: int
    upload_height: int
    original_bytes: int
    upload_bytes: int
    image_optimized: bool
    prepare_ms: int
    error: str | None = None


def prepare_translation_upload(
    screenshot: CapturedScreenshot,
) -> TranslationUploadImage:
    started_at = time.perf_counter()
    original_bytes = len(screenshot.png_bytes)

    try:
        with Image.open(BytesIO(screenshot.png_bytes)) as opened:
            image = opened.convert("RGB")
    except (OSError, SyntaxError, UnidentifiedImageError, ValueError) as exc:
        return TranslationUploadImage(
            screenshot=screenshot,
            original_width=screenshot.width,
            original_height=screenshot.height,
            upload_width=screenshot.width,
            upload_height=screenshot.height,
            original_bytes=original_bytes,
            upload_bytes=original_bytes,
            image_optimized=False,
            prepare_ms=_elapsed_ms(started_at),
            error=exc.__class__.__name__,
        )

    target_width, target_height = _target_upload_size(image.width, image.height)
    resized = (target_width, target_height) != (image.width, image.height)
    if resized:
        image = image.resize((target_width, target_height), Image.Resampling.LANCZOS)

    optimized_bytes = _encode_png(image)
    if not resized and len(optimized_bytes) >= original_bytes:
        upload = screenshot
        upload_bytes = original_bytes
        image_optimized = False
    else:
        upload_bytes = len(optimized_bytes)
        upload = CapturedScreenshot(
            region=screenshot.region,
            width=target_width,
            height=target_height,
            png_bytes=optimized_bytes,
        )
        image_optimized = resized or upload_bytes < original_bytes

    return TranslationUploadImage(
        screenshot=upload,
        original_width=screenshot.width,
        original_height=screenshot.height,
        upload_width=upload.width,
        upload_height=upload.height,
        original_bytes=original_bytes,
        upload_bytes=upload_bytes,
        image_optimized=image_optimized,
        prepare_ms=_elapsed_ms(started_at),
    )


def _target_upload_size(width: int, height: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return max(1, width), max(1, height)

    long_edge_scale = MAX_TRANSLATION_UPLOAD_LONG_EDGE / max(width, height)
    pixel_scale = math.sqrt(MAX_TRANSLATION_UPLOAD_PIXELS / max(1, width * height))
    scale = min(1.0, long_edge_scale, pixel_scale)
    if scale >= 1.0:
        return width, height

    return max(1, round(width * scale)), max(1, round(height * scale))


def _encode_png(image: Image.Image) -> bytes:
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _elapsed_ms(started_at: float) -> int:
    return max(0, round((time.perf_counter() - started_at) * 1000))
