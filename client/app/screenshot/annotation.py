from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from math import atan2, cos, pi, sin

from PIL import Image, ImageDraw

from client.app.screenshot.capture import CapturedScreenshot


DEFAULT_ANNOTATION_COLOR = (6, 201, 131)
DEFAULT_ANNOTATION_WIDTH = 3


@dataclass(frozen=True)
class ScreenshotAnnotation:
    kind: str
    points: tuple[tuple[int, int], ...]
    color: tuple[int, int, int] = DEFAULT_ANNOTATION_COLOR
    width: int = DEFAULT_ANNOTATION_WIDTH


def render_annotations(
    screenshot: CapturedScreenshot,
    annotations: tuple[ScreenshotAnnotation, ...],
) -> CapturedScreenshot:
    if not annotations:
        return screenshot

    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGBA")
    draw = ImageDraw.Draw(image)
    for annotation in annotations:
        _draw_annotation(image, draw, annotation)

    output = BytesIO()
    image.convert("RGB").save(output, format="PNG")
    return CapturedScreenshot(
        region=screenshot.region,
        width=screenshot.width,
        height=screenshot.height,
        png_bytes=output.getvalue(),
    )


def _draw_annotation(
    image: Image.Image,
    draw: ImageDraw.ImageDraw,
    annotation: ScreenshotAnnotation,
) -> None:
    if annotation.kind == "rectangle" and len(annotation.points) >= 2:
        draw.rectangle(
            _ordered_box(annotation.points[0], annotation.points[-1]),
            outline=annotation.color,
            width=annotation.width,
        )
    elif annotation.kind == "ellipse" and len(annotation.points) >= 2:
        draw.ellipse(
            _ordered_box(annotation.points[0], annotation.points[-1]),
            outline=annotation.color,
            width=annotation.width,
        )
    elif annotation.kind == "arrow" and len(annotation.points) >= 2:
        _draw_arrow(draw, annotation)
    elif annotation.kind == "pen" and len(annotation.points) >= 2:
        draw.line(
            annotation.points,
            fill=annotation.color,
            width=annotation.width,
            joint="curve",
        )
    elif annotation.kind == "mosaic" and len(annotation.points) >= 2:
        _draw_mosaic(image, annotation)


def _ordered_box(
    start: tuple[int, int],
    end: tuple[int, int],
) -> tuple[int, int, int, int]:
    left = min(start[0], end[0])
    top = min(start[1], end[1])
    right = max(start[0], end[0])
    bottom = max(start[1], end[1])
    return (left, top, right, bottom)


def _draw_arrow(draw: ImageDraw.ImageDraw, annotation: ScreenshotAnnotation) -> None:
    start = annotation.points[0]
    end = annotation.points[-1]
    draw.line([start, end], fill=annotation.color, width=annotation.width)

    angle = atan2(end[1] - start[1], end[0] - start[0])
    size = max(10, annotation.width * 4)
    left = (
        int(end[0] - size * cos(angle - pi / 6)),
        int(end[1] - size * sin(angle - pi / 6)),
    )
    right = (
        int(end[0] - size * cos(angle + pi / 6)),
        int(end[1] - size * sin(angle + pi / 6)),
    )
    draw.polygon([end, left, right], fill=annotation.color)


def _draw_mosaic(image: Image.Image, annotation: ScreenshotAnnotation) -> None:
    if len(annotation.points) < 2:
        return

    mask = Image.new("L", image.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    brush_size = _mosaic_brush_size(annotation.width)
    mask_draw.line(
        annotation.points,
        fill=255,
        width=brush_size,
        joint="curve",
    )
    radius = brush_size // 2
    for x, y in annotation.points:
        mask_draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)

    block_size = _mosaic_block_size(annotation.width)
    small_size = (
        max(1, image.width // block_size),
        max(1, image.height // block_size),
    )
    resampling = getattr(Image, "Resampling", Image).BILINEAR
    nearest = getattr(Image, "Resampling", Image).NEAREST
    pixelated = image.resize(small_size, resampling).resize(image.size, nearest)
    image.paste(pixelated, (0, 0), mask)


def _mosaic_brush_size(width: int) -> int:
    return max(4, width * 3)


def _mosaic_block_size(width: int) -> int:
    return max(8, width * 4)
