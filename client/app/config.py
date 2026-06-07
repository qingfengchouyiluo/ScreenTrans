from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from client.app.settings.store import default_settings_path, load_user_settings


@dataclass(frozen=True)
class ClientConfig:
    app_name: str
    app_version: str
    backend_url: str
    target_language: str
    settings_path: Path


def load_config(settings_path: Path | None = None) -> ClientConfig:
    resolved_settings_path = settings_path or default_settings_path()
    stored = load_user_settings(resolved_settings_path)

    return ClientConfig(
        app_name="Windows Screenshot Translator",
        app_version="0.1.0",
        backend_url=os.getenv(
            "SCREENSHOT_TRANSLATOR_BACKEND_URL",
            stored.get("backend_url", "http://127.0.0.1:8000"),
        ),
        target_language=os.getenv(
            "SCREENSHOT_TRANSLATOR_TARGET_LANGUAGE",
            stored.get("target_language", "zh-CN"),
        ),
        settings_path=resolved_settings_path,
    )

