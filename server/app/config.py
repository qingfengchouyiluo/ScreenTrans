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
    openai_compatible_base_url: str | None = None
    openai_compatible_api_key: str | None = None
    openai_compatible_model: str | None = None


def load_config() -> ServerConfig:
    return ServerConfig(
        app_name="Screenshot Translator API",
        app_version="0.1.0",
        environment=os.getenv("SCREENSHOT_TRANSLATOR_ENV", "development"),
        provider=_get_provider_name(),
        max_image_mb=int(os.getenv("SCREENSHOT_TRANSLATOR_MAX_IMAGE_MB", "10")),
        openai_compatible_base_url=_get_optional_env(
            "OPENAI_COMPATIBLE_BASE_URL",
            "CPAMC_BASE_URL",
            "OPENAI_BASE_URL",
        ),
        openai_compatible_api_key=_get_optional_env(
            "OPENAI_COMPATIBLE_API_KEY",
            "CPAMC_API_KEY",
            "OPENAI_API_KEY",
        ),
        openai_compatible_model=_get_optional_env(
            "OPENAI_COMPATIBLE_MODEL",
            "CPAMC_MODEL",
            "OPENAI_MODEL",
        ),
    )


def _get_provider_name() -> str:
    value = (
        os.getenv("TRANSLATION_PROVIDER")
        or os.getenv("SCREENSHOT_TRANSLATOR_PROVIDER")
        or "mock"
    )
    return value.strip().lower() or "mock"


def _get_optional_env(*names: str) -> str | None:
    value = None
    for name in names:
        value = os.getenv(name)
        if value is not None:
            break

    if value is None:
        return None

    stripped = value.strip()
    return stripped or None
