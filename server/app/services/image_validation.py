from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError


@dataclass(frozen=True)
class UploadedImage:
    filename: str
    content_type: str
    content: bytes
    width: int
    height: int


async def validate_uploaded_image(
    image: UploadFile,
    max_image_mb: int,
) -> UploadedImage:
    content = await image.read()
    max_bytes = max_image_mb * 1024 * 1024

    if not content:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image.")

    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail="Image too large.")

    try:
        with Image.open(BytesIO(content)) as opened:
            opened.verify()

        with Image.open(BytesIO(content)) as opened:
            width, height = opened.size
    except (SyntaxError, UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="Invalid or unsupported image.") from None

    if width <= 0 or height <= 0:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image.")

    return UploadedImage(
        filename=image.filename or "upload",
        content_type=image.content_type or "application/octet-stream",
        content=content,
        width=width,
        height=height,
    )
