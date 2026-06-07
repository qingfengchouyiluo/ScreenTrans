from __future__ import annotations

import json
from datetime import datetime, timezone

from client.app.translation.client import TranslationBlock, TranslationResult
from client.app.translation.history import (
    TranslationHistoryEntry,
    append_translation_history,
    default_history_path,
    load_translation_history,
)


def make_result(index: int = 1) -> TranslationResult:
    return TranslationResult(
        request_id=f"request_{index}",
        source_language="auto",
        target_language="zh-CN",
        image_width=120,
        image_height=80,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[1, 2, 3, 4],
                source_text="secret source text",
                translated_text=f"译文 {index}",
                confidence=0.99,
            )
        ],
    )


def test_default_history_path_lives_next_to_client_settings(tmp_path):
    settings_path = tmp_path / "settings.json"

    assert default_history_path(settings_path) == tmp_path / "translation_history.json"


def test_append_translation_history_saves_summary_without_image_or_api_secret(tmp_path):
    path = tmp_path / "translation_history.json"
    created_at = datetime(2026, 6, 8, 9, 30, 0, tzinfo=timezone.utc)

    entries = append_translation_history(
        path,
        make_result(),
        created_at=created_at,
    )

    assert entries == [
        TranslationHistoryEntry(
            created_at="2026-06-08T09:30:00+00:00",
            target_language="zh-CN",
            request_id="request_1",
            image_width=120,
            image_height=80,
            block_count=1,
            summary="译文 1",
        )
    ]

    raw_payload = json.loads(path.read_text(encoding="utf-8"))
    raw_text = json.dumps(raw_payload, ensure_ascii=False)
    assert "png_bytes" not in raw_text
    assert "source_text" not in raw_text
    assert "secret source text" not in raw_text
    assert "api_key" not in raw_text.lower()
    assert "sk-" not in raw_text


def test_append_translation_history_keeps_latest_ten_entries(tmp_path):
    path = tmp_path / "translation_history.json"

    for index in range(12):
        append_translation_history(
            path,
            make_result(index),
            created_at=datetime(2026, 6, 8, 9, index, 0, tzinfo=timezone.utc),
        )

    entries = load_translation_history(path)

    assert len(entries) == 10
    assert entries[0].request_id == "request_11"
    assert entries[-1].request_id == "request_2"
