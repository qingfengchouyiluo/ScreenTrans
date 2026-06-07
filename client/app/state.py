from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ClientState:
    latest_screenshot_path: Path | None = None
    latest_translation_request_id: str | None = None

