from __future__ import annotations

from server.app.config import ServerConfig
from server.app.providers.base import ImageTranslationProvider
from server.app.providers.mock_provider import MockTranslationProvider


SUPPORTED_TRANSLATION_PROVIDERS = ("mock",)


def create_translation_provider(config: ServerConfig) -> ImageTranslationProvider:
    provider_name = config.provider.strip().lower()

    if provider_name == "mock":
        return MockTranslationProvider()

    supported = ", ".join(SUPPORTED_TRANSLATION_PROVIDERS)
    raise ValueError(
        f"Unsupported translation provider: {config.provider}. "
        f"Supported providers: {supported}."
    )
