from __future__ import annotations

from io import BytesIO

from PIL import Image
from PySide6.QtWidgets import QApplication

from client.app.pinboard.pin_window import PinWindow
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


def make_png_screenshot(color: tuple[int, int, int]) -> CapturedScreenshot:
    image = Image.new("RGB", (24, 18), color=color)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=24, height=18),
        width=24,
        height=18,
        png_bytes=buffer.getvalue(),
    )


def test_pin_window_toggles_between_primary_and_alternate_image():
    app = QApplication.instance() or QApplication([])
    original = make_png_screenshot((240, 240, 240))
    translated = make_png_screenshot((20, 120, 220))
    window = PinWindow(translated, alternate_screenshot=original)

    try:
        assert window.current_screenshot is translated

        window.toggle_image()
        assert window.current_screenshot is original

        window.toggle_image()
        assert window.current_screenshot is translated
    finally:
        window.close()
        app.processEvents()


def test_pin_window_updates_images_and_keeps_toggle_behavior():
    app = QApplication.instance() or QApplication([])
    first = make_png_screenshot((240, 240, 240))
    original = make_png_screenshot((20, 120, 220))
    translated = make_png_screenshot((220, 80, 20))
    window = PinWindow(first)

    try:
        assert window.current_screenshot is first

        window.set_images(translated, alternate_screenshot=original)
        assert window.screenshot is translated
        assert window.current_screenshot is translated

        window.toggle_image()
        assert window.current_screenshot is original

        window.toggle_image()
        assert window.current_screenshot is translated
    finally:
        window.close()
        app.processEvents()
