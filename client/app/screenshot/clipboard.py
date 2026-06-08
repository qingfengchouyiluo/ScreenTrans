from __future__ import annotations

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from client.app.screenshot.capture import CapturedScreenshot


class QtScreenshotClipboard:
    def copy(self, screenshot: CapturedScreenshot) -> None:
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("QApplication is required before copying screenshots.")

        pixmap = QPixmap()
        if not pixmap.loadFromData(screenshot.png_bytes, "PNG"):
            raise ValueError("Unable to load screenshot for clipboard.")

        app.clipboard().setPixmap(pixmap)
