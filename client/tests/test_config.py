from __future__ import annotations

from client.app.config import load_config
from client.app.settings.store import save_user_settings


def test_load_config_uses_defaults(tmp_path):
    config = load_config(tmp_path / "missing.json")

    assert config.backend_url == "http://127.0.0.1:8000"
    assert config.target_language == "zh-CN"


def test_load_config_reads_user_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "ja",
        },
    )

    config = load_config(settings_path)

    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "ja"

