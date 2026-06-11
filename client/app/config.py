from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from client.app.settings.defaults import (
    DEFAULT_BACKEND_URL,
    DEFAULT_TARGET_LANGUAGE,
    DEFAULT_TRANSLATION_MODE,
    DEFAULT_TRANSLATION_SPEED,
)
from client.app.settings.store import default_settings_path, load_user_settings
from client.app.settings.store import save_user_settings
from client.app.hotkeys import HotkeyMap, normalize_function_hotkey
from client.app.translation.history import (
    TranslationHistoryEntry,
    default_history_path,
    load_translation_history,
)
from shared.local_server_config import (
    LocalServerConfig,
    default_local_server_config_path,
    load_local_server_config,
)
from shared.version import APP_NAME, APP_VERSION


TARGET_LANGUAGE_OPTIONS: dict[str, str] = {
    "zh-CN": "简体中文",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
}

TRANSLATION_MODE_OPTIONS: dict[str, str] = {
    "auto": "自动选择（推荐）",
    "vision": "视觉模型模式",
    "ocr_text": "OCR 快速模式",
}

TRANSLATION_SPEED_OPTIONS: dict[str, str] = {
    "balanced": "平衡（推荐）",
    "fast": "速度优先",
    "quality": "质量优先",
}


@dataclass(frozen=True)
class ClientConfig:
    app_name: str
    app_version: str
    backend_url: str
    target_language: str
    settings_path: Path
    local_server_config_path: Path
    local_server_config: LocalServerConfig
    help_readme_path: Path
    app_folder_path: Path = field(default_factory=Path)
    hotkeys: HotkeyMap = field(default_factory=HotkeyMap)
    translation_history_path: Path = field(default_factory=Path)
    translation_history: list[TranslationHistoryEntry] = field(default_factory=list)
    translation_mode: str = DEFAULT_TRANSLATION_MODE
    translation_speed: str = DEFAULT_TRANSLATION_SPEED


def load_config(settings_path: Path | None = None) -> ClientConfig:
    resolved_settings_path = settings_path or default_settings_path()
    local_config_path = default_local_server_config_path()
    history_path = default_history_path(resolved_settings_path)
    stored = load_user_settings(resolved_settings_path)
    target_language = normalize_target_language(
        os.getenv(
            "SCREENSHOT_TRANSLATOR_TARGET_LANGUAGE",
            stored.get("target_language", DEFAULT_TARGET_LANGUAGE),
        )
    )
    translation_mode = normalize_translation_mode(
        os.getenv(
            "SCREENSHOT_TRANSLATOR_TRANSLATION_MODE",
            stored.get("translation_mode", DEFAULT_TRANSLATION_MODE),
        )
    )
    translation_speed = normalize_translation_speed(
        os.getenv(
            "SCREENSHOT_TRANSLATOR_TRANSLATION_SPEED",
            stored.get("translation_speed", DEFAULT_TRANSLATION_SPEED),
        )
    )

    return ClientConfig(
        app_name=APP_NAME,
        app_version=APP_VERSION,
        backend_url=os.getenv(
            "SCREENSHOT_TRANSLATOR_BACKEND_URL",
            stored.get("backend_url", DEFAULT_BACKEND_URL),
        ),
        target_language=target_language,
        translation_mode=translation_mode,
        translation_speed=translation_speed,
        settings_path=resolved_settings_path,
        local_server_config_path=local_config_path,
        local_server_config=load_local_server_config(local_config_path),
        help_readme_path=default_help_readme_path(local_config_path),
        app_folder_path=default_app_folder_path(),
        hotkeys=normalize_hotkey_map(stored.get("hotkeys", {})),
        translation_history_path=history_path,
        translation_history=load_translation_history(history_path),
    )


def normalize_target_language(language: object) -> str:
    if not isinstance(language, str):
        return DEFAULT_TARGET_LANGUAGE

    normalized = language.strip()
    if normalized in TARGET_LANGUAGE_OPTIONS:
        return normalized

    return DEFAULT_TARGET_LANGUAGE


def save_target_language(settings_path: Path, target_language: str) -> None:
    settings = load_user_settings(settings_path)
    settings["target_language"] = normalize_target_language(target_language)
    save_user_settings(settings_path, settings)


def normalize_translation_mode(mode: object) -> str:
    if not isinstance(mode, str):
        return DEFAULT_TRANSLATION_MODE

    normalized = mode.strip()
    if normalized in TRANSLATION_MODE_OPTIONS:
        return normalized

    return DEFAULT_TRANSLATION_MODE


def save_translation_mode(settings_path: Path, translation_mode: str) -> None:
    settings = load_user_settings(settings_path)
    settings["translation_mode"] = normalize_translation_mode(translation_mode)
    save_user_settings(settings_path, settings)


def normalize_translation_speed(speed: object) -> str:
    if not isinstance(speed, str):
        return DEFAULT_TRANSLATION_SPEED

    normalized = speed.strip()
    if normalized in TRANSLATION_SPEED_OPTIONS:
        return normalized

    return DEFAULT_TRANSLATION_SPEED


def save_translation_speed(settings_path: Path, translation_speed: str) -> None:
    settings = load_user_settings(settings_path)
    settings["translation_speed"] = normalize_translation_speed(translation_speed)
    save_user_settings(settings_path, settings)


def normalize_hotkey_map(value: object) -> HotkeyMap:
    if not isinstance(value, dict):
        return HotkeyMap()

    capture = normalize_function_hotkey(value.get("capture"))
    pin = normalize_function_hotkey(value.get("pin"))
    translate = normalize_function_hotkey(value.get("translate"))
    if capture is None or pin is None or translate is None:
        return HotkeyMap()

    return HotkeyMap(capture=capture, pin=pin, translate=translate)


def save_hotkeys(settings_path: Path, hotkeys: HotkeyMap) -> None:
    normalized = normalize_hotkey_map(
        {
            "capture": hotkeys.capture,
            "pin": hotkeys.pin,
            "translate": hotkeys.translate,
        }
    )
    settings = load_user_settings(settings_path)
    settings["hotkeys"] = {
        "capture": normalized.capture,
        "pin": normalized.pin,
        "translate": normalized.translate,
    }
    save_user_settings(settings_path, settings)


def default_help_readme_path(local_server_config_path: Path) -> Path:
    if getattr(sys, "frozen", False):
        return local_server_config_path.parent.parent / "README.txt"

    return Path(__file__).resolve().parents[2] / "docs" / "windows-portable-readme.txt"


def default_app_folder_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[2]
