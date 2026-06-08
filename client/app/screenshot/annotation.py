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
        _draw_annotation(draw, annotation)

    output = BytesIO()
    image.convert("RGB").save(output, format="PNG")
    return CapturedScreenshot(
        region=screenshot.region,
        width=screenshot.width,
        height=screenshot.height,
        png_bytes=output.getvalue(),
    )


def _draw_annotation(draw: ImageDraw.ImageDraw, annotation: ScreenshotAnnotation) -> None:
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
