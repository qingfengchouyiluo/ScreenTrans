from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from client.app.history import TranslationHistory, TranslationHistoryEntry
from client.app.screenshot.capture import CapturedScreenshot


@dataclass
class ClientState:
    latest_screenshot_path: Path | None = None
    latest_screenshot: CapturedScreenshot | None = None
    latest_translated_screenshot: CapturedScreenshot | None = None
    latest_translation_request_id: str | None = None
    translation_history: list[TranslationHistoryEntry] = field(default_factory=list)

    def add_translation_history(self, entry: TranslationHistoryEntry) -> None:
        history = TranslationHistory(entries=self.translation_history)
        history.add(entry)
        self.translation_history = history.entries
