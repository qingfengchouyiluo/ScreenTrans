from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from client.app.config import ClientConfig
from client.app.ui.tray import ClientMainWindow


def test_main_window_exposes_language_and_backend_status_controls(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="Windows Screenshot Translator",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="ja",
        settings_path=Path(tmp_path / "settings.json"),
    )
    window = ClientMainWindow(config)

    try:
        language_codes = [
            window.target_language_combo.itemData(index)
            for index in range(window.target_language_combo.count())
        ]

        assert language_codes == ["zh-CN", "en", "ja", "ko"]
        assert window.current_target_language() == "ja"

        window.set_backend_connected("openai_compatible")
        window.set_last_request_id("openai_compatible_123")

        assert "connected" in window.connection_label.text()
        assert "openai_compatible" in window.provider_label.text()
        assert "openai_compatible_123" in window.request_id_label.text()
    finally:
        window.close()
        app.processEvents()
