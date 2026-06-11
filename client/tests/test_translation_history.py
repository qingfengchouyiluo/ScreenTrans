from __future__ import annotations

import json
from datetime import datetime, timezone

from client.app.translation.client import (
    TranslationBlock,
    TranslationDiagnostics,
    TranslationResult,
)
from client.app.translation.history import (
    TranslationHistoryEntry,
    append_translation_history,
    clear_translation_history,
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
        diagnostics=TranslationDiagnostics(
            provider="openai_compatible",
            model="local-text-model",
            real_api=True,
            image_width=120,
            image_height=80,
            block_count=1,
            parser_fallback_used=False,
            parser_mode="ocr_text_strict_json",
            translation_mode="ocr_text",
            client_total_ms=1234,
        ),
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
            provider="openai_compatible",
            translation_mode="ocr_text",
            model="local-text-model",
            total_ms=1234,
        )
    ]

    raw_payload = json.loads(path.read_text(encoding="utf-8"))
    raw_text = json.dumps(raw_payload, ensure_ascii=False)
    assert "png_bytes" not in raw_text
    assert "source_text" not in raw_text
    assert "secret source text" not in raw_text
    assert "api_key" not in raw_text.lower()
    assert "sk-" not in raw_text
    assert raw_payload[0]["provider"] == "openai_compatible"
    assert raw_payload[0]["translation_mode"] == "ocr_text"
    assert raw_payload[0]["model"] == "local-text-model"
    assert raw_payload[0]["total_ms"] == 1234


def test_load_translation_history_accepts_legacy_records_without_diagnostics(tmp_path):
    path = tmp_path / "translation_history.json"
    path.write_text(
        json.dumps(
            [
                {
                    "created_at": "2026-06-08T09:30:00+00:00",
                    "target_language": "zh-CN",
                    "request_id": "legacy_request",
                    "image_width": 120,
                    "image_height": 80,
                    "block_count": 1,
                    "summary": "旧记录",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    entries = load_translation_history(path)

    assert entries == [
        TranslationHistoryEntry(
            created_at="2026-06-08T09:30:00+00:00",
            target_language="zh-CN",
            request_id="legacy_request",
            image_width=120,
            image_height=80,
            block_count=1,
            summary="旧记录",
        )
    ]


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


def test_clear_translation_history_removes_saved_entries_without_touching_images(tmp_path):
    path = tmp_path / "translation_history.json"
    append_translation_history(path, make_result())

    entries = clear_translation_history(path)

    assert entries == []
    assert load_translation_history(path) == []
    raw_payload = json.loads(path.read_text(encoding="utf-8"))
    assert raw_payload == []
