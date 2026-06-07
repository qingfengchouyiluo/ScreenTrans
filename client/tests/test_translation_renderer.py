from __future__ import annotations

from io import BytesIO

from PIL import Image

from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation.client import TranslationBlock, TranslationResult
from client.app.translation.renderer import TranslationOverlayRenderer


def make_screenshot(width: int = 100, height: int = 60) -> CapturedScreenshot:
    image = Image.new("RGB", (width, height), color=(220, 40, 40))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return CapturedScreenshot(
        region=ScreenRegion(x=5, y=10, width=width, height=height),
        width=width,
        height=height,
        png_bytes=buffer.getvalue(),
    )


def make_result() -> TranslationResult:
    return TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=100,
        image_height=60,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 12, 50, 24],
                source_text="source",
                translated_text="Translated",
                confidence=0.99,
            )
        ],
    )


def test_renderer_covers_bbox_and_keeps_screenshot_geometry():
    screenshot = make_screenshot()
    rendered = TranslationOverlayRenderer().render(screenshot, make_result())

    assert rendered.region == screenshot.region
    assert rendered.width == screenshot.width
    assert rendered.height == screenshot.height
    assert rendered.png_bytes != screenshot.png_bytes

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    assert output.getpixel((58, 34)) == (255, 255, 245)
    assert output.getpixel((2, 2)) == (220, 40, 40)


def test_renderer_clips_bbox_to_image_bounds():
    screenshot = make_screenshot(40, 30)
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=40,
        image_height=30,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[30, 20, 50, 50],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    assert output.size == (40, 30)
    assert output.getpixel((39, 29)) == (255, 255, 245)
