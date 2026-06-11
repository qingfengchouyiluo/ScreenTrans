from __future__ import annotations

from io import BytesIO

from PIL import Image
from PySide6.QtWidgets import QApplication

from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.screenshot.clipboard import QtScreenshotClipboard
from client.app.screenshot import clipboard as clipboard_module


class FakeClipboard:
    def __init__(self) -> None:
        self.pixmap = None

    def setPixmap(self, pixmap) -> None:
        self.pixmap = pixmap


class FakeApplication:
    def __init__(self) -> None:
        self.fake_clipboard = FakeClipboard()

    def clipboard(self) -> FakeClipboard:
        return self.fake_clipboard


def test_qt_screenshot_clipboard_copies_png_to_clipboard(monkeypatch):
    _app = QApplication.instance() or QApplication([])
    fake_app = FakeApplication()
    monkeypatch.setattr(
        clipboard_module.QApplication,
        "instance",
        lambda: fake_app,
    )
    image = Image.new("RGB", (24, 18), color=(40, 120, 220))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=24, height=18),
        width=24,
        height=18,
        png_bytes=buffer.getvalue(),
    )

    QtScreenshotClipboard().copy(screenshot)

    pixmap = fake_app.fake_clipboard.pixmap
    assert not pixmap.isNull()
    assert pixmap.width() == 24
    assert pixmap.height() == 18
