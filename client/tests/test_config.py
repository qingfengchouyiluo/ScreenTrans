from __future__ import annotations

from client.app import config as config_module
from client.app.config import load_config
from client.app.hotkeys import HotkeyMap
from client.app.settings.store import save_user_settings


def test_load_config_uses_defaults(tmp_path):
    config = load_config(tmp_path / "missing.json")

    assert config.app_name == "ScreenTrans"
    assert config.backend_url == "http://127.0.0.1:8000"
    assert config.target_language == "zh-CN"
    assert config.help_readme_path.name == "windows-portable-readme.txt"
    assert config.help_readme_path.parent.name == "docs"
    assert config_module.DEFAULT_TARGET_LANGUAGE == "zh-CN"
    assert config_module.TARGET_LANGUAGE_OPTIONS["zh-CN"] == "简体中文"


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


def test_load_config_reads_hotkey_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "hotkeys": {
                "capture": "F5",
                "pin": "F6",
                "translate": "F7",
            },
        },
    )

    config = load_config(settings_path)

    assert config.hotkeys == HotkeyMap(capture="F5", pin="F6", translate="F7")


def test_load_config_falls_back_for_invalid_hotkey_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "hotkeys": {
                "capture": "Ctrl+Alt+T",
                "pin": "F25",
                "translate": "",
            },
        },
    )

    config = load_config(settings_path)

    assert config.hotkeys == HotkeyMap()


def test_save_target_language_preserves_other_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "zh-CN",
        },
    )

    config_module.save_target_language(settings_path, "en")

    config = load_config(settings_path)
    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "en"


def test_save_hotkeys_preserves_other_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "zh-CN",
        },
    )

    config_module.save_hotkeys(
        settings_path,
        HotkeyMap(capture="F8", pin="F9", translate="F10"),
    )

    config = load_config(settings_path)
    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "zh-CN"
    assert config.hotkeys == HotkeyMap(capture="F8", pin="F9", translate="F10")


def test_load_config_falls_back_for_unsupported_target_language(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(settings_path, {"target_language": "unsupported"})

    config = load_config(settings_path)

    assert config.target_language == config_module.DEFAULT_TARGET_LANGUAGE
