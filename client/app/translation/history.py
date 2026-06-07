from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from client.app.translation.client import TranslationResult


MAX_TRANSLATION_HISTORY_ENTRIES = 10
MAX_TRANSLATION_SUMMARY_CHARS = 300


@dataclass(frozen=True)
class TranslationHistoryEntry:
    created_at: str
    target_language: str
    request_id: str
    image_width: int
    image_height: int
    block_count: int
    summary: str


def default_history_path(settings_path: Path) -> Path:
    return settings_path.with_name("translation_history.json")


def append_translation_history(
    path: Path,
    result: TranslationResult,
    created_at: datetime | None = None,
) -> list[TranslationHistoryEntry]:
    entry = create_translation_history_entry(result, created_at=created_at)
    entries = [entry, *load_translation_history(path)]
    entries = entries[:MAX_TRANSLATION_HISTORY_ENTRIES]
    save_translation_history(path, entries)
    return entries


def create_translation_history_entry(
    result: TranslationResult,
    created_at: datetime | None = None,
) -> TranslationHistoryEntry:
    timestamp = created_at or datetime.now(timezone.utc)
    return TranslationHistoryEntry(
        created_at=timestamp.replace(microsecond=0).isoformat(),
        target_language=result.target_language,
        request_id=result.request_id,
        image_width=result.image_width,
        image_height=result.image_height,
        block_count=len(result.blocks),
        summary=build_translation_summary(result),
    )


def load_translation_history(path: Path) -> list[TranslationHistoryEntry]:
    if not path.exists():
        return []

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    if not isinstance(payload, list):
        return []

    entries: list[TranslationHistoryEntry] = []
    for item in payload:
        entry = _parse_history_entry(item)
        if entry is not None:
            entries.append(entry)

    return entries[:MAX_TRANSLATION_HISTORY_ENTRIES]


def save_translation_history(
    path: Path,
    entries: list[TranslationHistoryEntry],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(entry) for entry in entries[:MAX_TRANSLATION_HISTORY_ENTRIES]]
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_translation_summary(result: TranslationResult) -> str:
    texts = [
        block.translated_text.strip()
        for block in result.blocks
        if block.translated_text.strip()
    ]
    summary = " ".join(texts).strip() or "无译文"
    summary = " ".join(summary.split())
    if len(summary) <= MAX_TRANSLATION_SUMMARY_CHARS:
        return summary

    return f"{summary[:MAX_TRANSLATION_SUMMARY_CHARS - 1]}…"


def _parse_history_entry(item: Any) -> TranslationHistoryEntry | None:
    if not isinstance(item, dict):
        return None

    try:
        return TranslationHistoryEntry(
            created_at=str(item["created_at"]),
            target_language=str(item["target_language"]),
            request_id=str(item["request_id"]),
            image_width=int(item["image_width"]),
            image_height=int(item["image_height"]),
            block_count=int(item["block_count"]),
            summary=str(item["summary"]),
        )
    except (KeyError, TypeError, ValueError):
        return None
