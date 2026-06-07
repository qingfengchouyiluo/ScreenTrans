from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont

from client.app.screenshot.capture import CapturedScreenshot
from client.app.translation.client import TranslationResult


class TranslationRenderer(Protocol):
    def render(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> CapturedScreenshot: ...


class TranslationOverlayRenderer:
    def render(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> CapturedScreenshot:
        image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
        draw = ImageDraw.Draw(image)

        for block in result.blocks:
            x, y, width, height = _clip_bbox(block.bbox, image.width, image.height)
            if width <= 0 or height <= 0:
                continue

            draw.rectangle(
                [x, y, x + width - 1, y + height - 1],
                fill=(255, 255, 245),
            )
            font = _fit_font(block.translated_text, width, height)
            text_x = x + 4
            text_y = y + max(2, (height - _text_height(font)) // 2)
            safe_text = _safe_text(block.translated_text, font)
            draw.text((text_x, text_y), safe_text, fill=(20, 24, 32), font=font)

        output = BytesIO()
        image.save(output, format="PNG")

        return CapturedScreenshot(
            region=screenshot.region,
            width=image.width,
            height=image.height,
            png_bytes=output.getvalue(),
        )


def _clip_bbox(bbox: list[int], image_width: int, image_height: int) -> tuple[int, int, int, int]:
    x, y, width, height = bbox
    x = max(0, x)
    y = max(0, y)
    right = min(image_width, x + max(0, width))
    bottom = min(image_height, y + max(0, height))
    return x, y, right - x, bottom - y


def _fit_font(text: str, width: int, height: int) -> ImageFont.ImageFont:
    max_size = max(10, min(28, height - 4))
    min_size = 8

    for size in range(max_size, min_size - 1, -1):
        font = _load_font(size)
        text_width = _text_width(text, font)
        if text_width <= max(1, width - 8):
            return font

    return _load_font(min_size)


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in _font_candidates():
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue

    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _font_candidates() -> list[Path]:
    windows_fonts = Path("C:/Windows/Fonts")
    return [
        windows_fonts / "msyh.ttc",
        windows_fonts / "simhei.ttf",
        windows_fonts / "simsun.ttc",
        windows_fonts / "arial.ttf",
    ]


def _text_width(text: str, font: ImageFont.ImageFont) -> int:
    bbox = font.getbbox(_safe_text(text, font))
    return bbox[2] - bbox[0]


def _text_height(font: ImageFont.ImageFont) -> int:
    bbox = font.getbbox("Ag")
    return bbox[3] - bbox[1]


def _safe_text(text: str, font: ImageFont.ImageFont) -> str:
    try:
        font.getbbox(text)
        return text
    except UnicodeEncodeError:
        return text.encode("ascii", errors="replace").decode("ascii")

