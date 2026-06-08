from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from client.app.screenshot.capture import CapturedScreenshot


class QtScreenshotSaver:
    def save(self, screenshot: CapturedScreenshot) -> bool:
        path, _selected_filter = QFileDialog.getSaveFileName(
            None,
            "保存截图",
            "screenshot.png",
            "PNG 图片 (*.png)",
        )
        if not path:
            return False

        target = Path(path)
        if target.suffix.lower() != ".png":
            target = target.with_suffix(".png")
        target.write_bytes(screenshot.png_bytes)
        return True
