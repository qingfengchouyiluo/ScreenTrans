from __future__ import annotations

from pydantic import BaseModel, Field


class TranslationBlock(BaseModel):
    id: str
    bbox: list[int] = Field(min_length=4, max_length=4)
    source_text: str
    translated_text: str
    confidence: float


class TranslationDiagnostics(BaseModel):
    provider: str
    model: str
    real_api: bool
    image_width: int
    image_height: int
    block_count: int
    parser_fallback_used: bool
    parser_mode: str
    error_type: str | None = None
    retry_count: int = 0
    retry_succeeded: bool = False
    zero_blocks: bool = False


class TranslateImageResponse(BaseModel):
    request_id: str
    source_language: str
    target_language: str
    image_width: int
    image_height: int
    blocks: list[TranslationBlock]
    diagnostics: TranslationDiagnostics | None = None
