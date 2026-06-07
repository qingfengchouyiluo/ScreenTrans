from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from client.app.settings.defaults import DEFAULT_BACKEND_URL, DEFAULT_TARGET_LANGUAGE
from client.app.settings.store import default_settings_path, load_user_settings
from client.app.settings.store import save_user_settings
from shared.local_server_config import (
    LocalServerConfig,
    default_local_server_config_path,
    load_local_server_config,
)


TARGET_LANGUAGE_OPTIONS: dict[str, str] = {
    "zh-CN": "简体中文",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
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


def load_config(settings_path: Path | None = None) -> ClientConfig:
    resolved_settings_path = settings_path or default_settings_path()
    local_config_path = default_local_server_config_path()
    stored = load_user_settings(resolved_settings_path)
    target_language = normalize_target_language(
        os.getenv(
            "SCREENSHOT_TRANSLATOR_TARGET_LANGUAGE",
            stored.get("target_language", DEFAULT_TARGET_LANGUAGE),
        )
    )

    return ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url=os.getenv(
            "SCREENSHOT_TRANSLATOR_BACKEND_URL",
            stored.get("backend_url", DEFAULT_BACKEND_URL),
        ),
        target_language=target_language,
        settings_path=resolved_settings_path,
        local_server_config_path=local_config_path,
        local_server_config=load_local_server_config(local_config_path),
        help_readme_path=default_help_readme_path(local_config_path),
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


def default_help_readme_path(local_server_config_path: Path) -> Path:
    if getattr(sys, "frozen", False):
        return local_server_config_path.parent.parent / "README.txt"

    return Path(__file__).resolve().parents[2] / "docs" / "windows-portable-readme.txt"
