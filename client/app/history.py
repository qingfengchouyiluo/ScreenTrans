from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from client.app.screenshot.capture import CapturedScreenshot
from client.app.translation.client import TranslationResult


@dataclass(frozen=True)
class TranslationHistoryEntry:
    timestamp: datetime
    target_language: str
    provider: str
    request_id: str
    screenshot_width: int
    screenshot_height: int
    block_count: int
    translated_text: str
    original_screenshot: CapturedScreenshot
    translated_screenshot: CapturedScreenshot

    @classmethod
    def from_translation(
        cls,
        *,
        original_screenshot: CapturedScreenshot,
        translated_screenshot: CapturedScreenshot,
        result: TranslationResult,
        provider: str,
        timestamp: datetime | None = None,
    ) -> TranslationHistoryEntry:
        return cls(
            timestamp=timestamp or datetime.now(),
            target_language=result.target_language,
            provider=provider,
            request_id=result.request_id,
            screenshot_width=result.image_width,
            screenshot_height=result.image_height,
            block_count=len(result.blocks),
            translated_text="\n".join(
                block.translated_text for block in result.blocks if block.translated_text
            ),
            original_screenshot=original_screenshot,
            translated_screenshot=translated_screenshot,
        )


@dataclass
class TranslationHistory:
    entries: list[TranslationHistoryEntry] = field(default_factory=list)
    max_entries: int = 20

    def add(self, entry: TranslationHistoryEntry) -> None:
        self.entries.insert(0, entry)
        del self.entries[self.max_entries :]
