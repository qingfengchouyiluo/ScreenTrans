from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from client.app.screenshot.capture import CapturedScreenshot


@dataclass
class ClientState:
    latest_screenshot_path: Path | None = None
    latest_screenshot: CapturedScreenshot | None = None
    latest_translated_screenshot: CapturedScreenshot | None = None
    latest_translation_request_id: str | None = None
