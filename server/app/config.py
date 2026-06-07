from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ServerConfig:
    app_name: str
    app_version: str
    environment: str
    provider: str
    max_image_mb: int


def load_config() -> ServerConfig:
    return ServerConfig(
        app_name="Screenshot Translator API",
        app_version="0.1.0",
        environment=os.getenv("SCREENSHOT_TRANSLATOR_ENV", "development"),
        provider=os.getenv("SCREENSHOT_TRANSLATOR_PROVIDER", "mock"),
        max_image_mb=int(os.getenv("SCREENSHOT_TRANSLATOR_MAX_IMAGE_MB", "10")),
    )

