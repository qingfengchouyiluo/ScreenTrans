from __future__ import annotations

from server.app.config import ServerConfig
from server.app.providers.base import ImageTranslationProvider
from server.app.providers.mock_provider import MockTranslationProvider
from server.app.providers.openai_compatible_provider import (
    OpenAICompatibleProviderConfig,
    OpenAICompatibleTranslationProvider,
)


SUPPORTED_TRANSLATION_PROVIDERS = ("mock", "openai_compatible", "cpamc")


def create_translation_provider(config: ServerConfig) -> ImageTranslationProvider:
    provider_name = config.provider.strip().lower()

    if provider_name == "mock":
        return MockTranslationProvider()

    if provider_name in {"openai_compatible", "cpamc"}:
        return OpenAICompatibleTranslationProvider(
            _build_openai_compatible_config(config)
        )

    supported = ", ".join(SUPPORTED_TRANSLATION_PROVIDERS)
    raise ValueError(
        f"Unsupported translation provider: {config.provider}. "
        f"Supported providers: {supported}."
    )


def _build_openai_compatible_config(
    config: ServerConfig,
) -> OpenAICompatibleProviderConfig:
    required_values = {
        "OPENAI_COMPATIBLE_BASE_URL": config.openai_compatible_base_url,
        "OPENAI_COMPATIBLE_API_KEY": config.openai_compatible_api_key,
        "OPENAI_COMPATIBLE_MODEL": config.openai_compatible_model,
    }
    missing = [
        name
        for name, value in required_values.items()
        if value is None or value.strip() == ""
    ]

    if missing:
        raise ValueError(
            "OpenAI-compatible provider requires missing configuration: "
            f"{', '.join(missing)}."
        )

    return OpenAICompatibleProviderConfig(
        base_url=config.openai_compatible_base_url or "",
        api_key=config.openai_compatible_api_key or "",
        model=config.openai_compatible_model or "",
        text_model=config.openai_compatible_text_model or "",
        text_timeout_seconds=config.openai_compatible_text_timeout_seconds,
        text_retry_enabled=config.openai_compatible_text_retry_enabled,
    )
