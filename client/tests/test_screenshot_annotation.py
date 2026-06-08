from __future__ import annotations

from io import BytesIO

from PIL import Image

from client.app.screenshot.annotation import ScreenshotAnnotation, render_annotations
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


def test_mosaic_annotation_pixelates_only_selected_area():
    image = Image.new("RGB", (12, 12), color=(255, 255, 255))
    for x in range(4, 8):
        for y in range(4, 8):
            image.putpixel((x, y), (x * 20, y * 20, 40))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=12, height=12),
        width=12,
        height=12,
        png_bytes=buffer.getvalue(),
    )

    rendered = render_annotations(
        screenshot,
        (
            ScreenshotAnnotation(
                kind="mosaic",
                points=((4, 4), (8, 8)),
                width=4,
            ),
        ),
    )
    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")

    assert output.getpixel((11, 0)) == (255, 255, 255)
    assert output.getpixel((4, 4)) == output.getpixel((7, 7))
    assert output.getpixel((4, 4)) != image.getpixel((4, 4))


def test_mosaic_annotation_follows_brush_path_without_pixelating_full_box():
    image = Image.new("RGB", (16, 16), color=(255, 255, 255))
    for x in range(16):
        for y in range(16):
            image.putpixel((x, y), (x * 11, y * 13, (x + y) * 7))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=16, height=16),
        width=16,
        height=16,
        png_bytes=buffer.getvalue(),
    )

    rendered = render_annotations(
        screenshot,
        (
            ScreenshotAnnotation(
                kind="mosaic",
                points=((3, 3), (9, 3), (9, 9)),
                width=2,
            ),
        ),
    )
    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")

    assert output.getpixel((5, 3)) != image.getpixel((5, 3))
    assert output.getpixel((9, 7)) != image.getpixel((9, 7))
    assert output.getpixel((4, 9)) == image.getpixel((4, 9))
