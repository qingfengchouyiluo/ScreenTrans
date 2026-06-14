from __future__ import annotations

import sys

from client.app import config as config_module
from client.app.config import load_config
from client.app.hotkeys import HotkeyMap
from client.app.settings.store import save_user_settings
from client.app.translation.history import (
    TranslationHistoryEntry,
    default_history_path,
    save_translation_history,
)


def test_load_config_uses_defaults(tmp_path):
    config = load_config(tmp_path / "missing.json")

    assert config.app_name == "ScreenTrans"
    assert config.backend_url == "http://127.0.0.1:8000"
    assert config.target_language == "zh-CN"
    assert config.translation_mode == "auto"
    assert config.translation_speed == "balanced"
    assert config.help_readme_path.name == "windows-portable-readme.txt"
    assert config.help_readme_path.parent.name == "docs"
    assert config.app_folder_path.name == "Screenshot translation"
    assert config_module.DEFAULT_TARGET_LANGUAGE == "zh-CN"
    assert config_module.TARGET_LANGUAGE_OPTIONS["zh-CN"] == "简体中文"
    assert config_module.TRANSLATION_MODE_OPTIONS["auto"] == "自动选择（推荐）"
    assert config_module.TRANSLATION_MODE_OPTIONS["ocr_text"] == "OCR 快速模式"
    assert config_module.TRANSLATION_SPEED_OPTIONS["fast"] == "速度优先"


def test_default_help_readme_path_uses_executable_dir_when_frozen(
    tmp_path,
    monkeypatch,
):
    executable = tmp_path / "portable" / "ScreenTrans.exe"
    local_config = tmp_path / "appdata" / "ScreenTrans" / "server.local.ps1"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    readme_path = config_module.default_help_readme_path(local_config)

    assert readme_path == tmp_path / "portable" / "README.txt"


def test_load_config_reads_user_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "ja",
            "translation_mode": "ocr_text",
            "translation_speed": "fast",
        },
    )

    config = load_config(settings_path)

    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "ja"
    assert config.translation_mode == "ocr_text"
    assert config.translation_speed == "fast"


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


def test_load_config_reads_translation_history_file(tmp_path):
    settings_path = tmp_path / "settings.json"
    history_path = default_history_path(settings_path)
    save_translation_history(
        history_path,
        [
            TranslationHistoryEntry(
                created_at="2026-06-08T09:30:00+00:00",
                target_language="zh-CN",
                request_id="request_1",
                image_width=120,
                image_height=80,
                block_count=1,
                summary="译文摘要",
            )
        ],
    )

    config = load_config(settings_path)

    assert config.translation_history_path == history_path
    assert config.translation_history[0].request_id == "request_1"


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


def test_save_translation_mode_preserves_other_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "zh-CN",
            "translation_mode": "vision",
        },
    )

    config_module.save_translation_mode(settings_path, "ocr_text")

    config = load_config(settings_path)
    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "zh-CN"
    assert config.translation_mode == "ocr_text"


def test_save_translation_speed_preserves_other_settings(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(
        settings_path,
        {
            "backend_url": "http://127.0.0.1:9000",
            "target_language": "zh-CN",
            "translation_speed": "balanced",
        },
    )

    config_module.save_translation_speed(settings_path, "quality")

    config = load_config(settings_path)
    assert config.backend_url == "http://127.0.0.1:9000"
    assert config.target_language == "zh-CN"
    assert config.translation_speed == "quality"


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


def test_load_config_falls_back_for_unsupported_translation_mode(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(settings_path, {"translation_mode": "unsupported"})

    config = load_config(settings_path)

    assert config.translation_mode == config_module.DEFAULT_TRANSLATION_MODE


def test_load_config_falls_back_for_unsupported_translation_speed(tmp_path):
    settings_path = tmp_path / "settings.json"
    save_user_settings(settings_path, {"translation_speed": "unsupported"})

    config = load_config(settings_path)

    assert config.translation_speed == config_module.DEFAULT_TRANSLATION_SPEED
