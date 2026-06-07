from __future__ import annotations

from pydantic import BaseModel, Field


class TranslationBlock(BaseModel):
    id: str
    bbox: list[int] = Field(min_length=4, max_length=4)
    source_text: str
    translated_text: str
    confidence: float


class TranslateImageResponse(BaseModel):
    request_id: str
    source_language: str
    target_language: str
    image_width: int
    image_height: int
    blocks: list[TranslationBlock]

