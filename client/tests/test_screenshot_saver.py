from __future__ import annotations

from datetime import datetime

from client.app.screenshot import saver as saver_module
from client.app.screenshot.saver import QtScreenshotSaver


def test_default_screenshot_filename_uses_screentrans_timestamp():
    assert (
        saver_module.default_screenshot_filename(datetime(2026, 6, 8, 13, 4, 5))
        == "ScreenTrans-20260608-130405.png"
    )


def test_qt_screenshot_saver_uses_friendly_default_filename(monkeypatch):
    observed_default_paths: list[str] = []

    def fake_get_save_file_name(_parent, _title, default_path, _filter):
        observed_default_paths.append(default_path)
        return "", ""

    monkeypatch.setattr(
        "client.app.screenshot.saver.QFileDialog.getSaveFileName",
        fake_get_save_file_name,
    )
    saver = QtScreenshotSaver(
        now_factory=lambda: datetime(2026, 6, 8, 13, 4, 5)
    )

    assert saver.save(None) is False
    assert observed_default_paths == ["ScreenTrans-20260608-130405.png"]
