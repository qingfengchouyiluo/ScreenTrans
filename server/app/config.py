from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from shared.local_server_config import (
    LocalServerConfig,
    load_local_server_config,
)
from shared.version import API_APP_NAME, APP_VERSION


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
    openai_compatible_text_model: str | None = None
    openai_compatible_text_timeout_seconds: float = 30.0
    openai_compatible_text_retry_enabled: bool = False


def load_config(
    local_config_path: Path | None = None,
    *,
    prefer_local_config: bool = False,
) -> ServerConfig:
    local_config = (
        load_local_server_config(local_config_path)
        if local_config_path is not None
        else LocalServerConfig()
    )
    return ServerConfig(
        app_name=API_APP_NAME,
        app_version=APP_VERSION,
        environment=os.getenv("SCREENSHOT_TRANSLATOR_ENV", "development"),
        provider=_get_provider_name(local_config, prefer_local_config),
        max_image_mb=int(os.getenv("SCREENSHOT_TRANSLATOR_MAX_IMAGE_MB", "10")),
        openai_compatible_base_url=_get_optional_env(
            "OPENAI_COMPATIBLE_BASE_URL",
            "CPAMC_BASE_URL",
            "OPENAI_BASE_URL",
            fallback=local_config.base_url,
            prefer_fallback=prefer_local_config,
        ),
        openai_compatible_api_key=_get_optional_env(
            "OPENAI_COMPATIBLE_API_KEY",
            "CPAMC_API_KEY",
            "OPENAI_API_KEY",
            fallback=local_config.api_key,
            prefer_fallback=prefer_local_config,
        ),
        openai_compatible_model=_get_optional_env(
            "OPENAI_COMPATIBLE_MODEL",
            "CPAMC_MODEL",
            "OPENAI_MODEL",
            fallback=local_config.model,
            prefer_fallback=prefer_local_config,
        ),
        openai_compatible_text_model=_get_optional_env(
            "OPENAI_COMPATIBLE_TEXT_MODEL",
            "CPAMC_TEXT_MODEL",
            "OPENAI_TEXT_MODEL",
            fallback=local_config.text_model,
            prefer_fallback=prefer_local_config,
        ),
        openai_compatible_text_timeout_seconds=_get_float_env(
            "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS",
            fallback=local_config.text_timeout_seconds,
            prefer_fallback=prefer_local_config,
        ),
        openai_compatible_text_retry_enabled=_get_bool_env(
            "OPENAI_COMPATIBLE_TEXT_RETRY",
            fallback=local_config.text_retry_enabled,
            prefer_fallback=prefer_local_config,
        ),
    )


def _get_provider_name(
    local_config: LocalServerConfig,
    prefer_local_config: bool = False,
) -> str:
    if prefer_local_config and local_config.provider.strip():
        return local_config.provider.strip().lower()

    value = (
        os.getenv("TRANSLATION_PROVIDER")
        or os.getenv("SCREENSHOT_TRANSLATOR_PROVIDER")
        or local_config.provider
        or "mock"
    )
    return value.strip().lower() or "mock"


def _get_optional_env(
    *names: str,
    fallback: str = "",
    prefer_fallback: bool = False,
) -> str | None:
    stripped_fallback = fallback.strip()
    if prefer_fallback and stripped_fallback:
        return stripped_fallback

    value = None
    for name in names:
        value = os.getenv(name)
        if value is not None:
            break

    if value is None:
        return stripped_fallback or None

    stripped = value.strip()
    return stripped or None


def _get_float_env(
    name: str,
    fallback: float,
    prefer_fallback: bool = False,
) -> float:
    if prefer_fallback:
        return max(1.0, fallback)

    value = os.getenv(name)
    if value is None or not value.strip():
        return fallback
    try:
        parsed = float(value.strip())
    except ValueError:
        return fallback
    return max(1.0, parsed)


def _get_bool_env(
    name: str,
    fallback: bool,
    prefer_fallback: bool = False,
) -> bool:
    if prefer_fallback:
        return fallback

    value = os.getenv(name)
    if value is None or not value.strip():
        return fallback
    return value.strip().lower() in {"1", "true", "yes", "on"}
