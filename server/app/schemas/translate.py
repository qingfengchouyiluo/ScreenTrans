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
    translation_mode: str = "vision"
    error_type: str | None = None
    retry_count: int = 0
    retry_succeeded: bool = False
    zero_blocks: bool = False
    original_image_width: int | None = None
    original_image_height: int | None = None
    upload_image_width: int | None = None
    upload_image_height: int | None = None
    original_image_bytes: int | None = None
    upload_image_bytes: int | None = None
    image_optimized: bool = False
    image_optimization_error: str | None = None
    client_prepare_ms: int | None = None
    client_http_ms: int | None = None
    client_total_ms: int | None = None
    backend_total_ms: int | None = None
    model_call_ms: int | None = None
    parse_ms: int | None = None
    retry_model_call_ms: int | None = None
    ocr_ms: int | None = None
    text_translation_ms: int | None = None
    ocr_raw_block_count: int | None = None
    ocr_merged_block_count: int | None = None
    ocr_prompt_block_count: int | None = None


class TranslateImageResponse(BaseModel):
    request_id: str
    source_language: str
    target_language: str
    image_width: int
    image_height: int
    blocks: list[TranslationBlock]
    diagnostics: TranslationDiagnostics | None = None
