from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from client.app.screenshot.capture import CapturedScreenshot


def default_screenshot_filename(now: datetime | None = None) -> str:
    timestamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    return f"ScreenTrans-{timestamp}.png"


class QtScreenshotSaver:
    def __init__(
        self,
        now_factory: Callable[[], datetime] | None = None,
    ) -> None:
        self._now_factory = now_factory or datetime.now

    def save(self, screenshot: CapturedScreenshot) -> bool:
        path, _selected_filter = QFileDialog.getSaveFileName(
            None,
            "保存截图",
            default_screenshot_filename(self._now_factory()),
            "PNG 图片 (*.png)",
        )
        if not path:
            return False

        target = Path(path)
        if target.suffix.lower() != ".png":
            target = target.with_suffix(".png")
        target.write_bytes(screenshot.png_bytes)
        return True
