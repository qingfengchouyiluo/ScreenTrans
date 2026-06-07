from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def default_settings_path() -> Path:
    app_data = os.getenv("APPDATA")
    if app_data:
        return Path(app_data) / "ScreenshotTranslator" / "settings.json"
    return Path.home() / ".screenshot-translator" / "settings.json"


def load_user_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    if not isinstance(data, dict):
        return {}

    return data


def save_user_settings(path: Path, settings: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2, sort_keys=True), encoding="utf-8")

