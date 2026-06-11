from __future__ import annotations

from server.app.config import ServerConfig
from server.app.providers.factory import create_translation_provider
from server.app.providers.mock_provider import MockTranslationProvider
from server.app.providers.openai_compatible_provider import (
    OpenAICompatibleTranslationProvider,
)


def make_config(
    provider: str = "mock",
    openai_compatible_base_url: str | None = None,
    openai_compatible_api_key: str | None = None,
    openai_compatible_model: str | None = None,
    openai_compatible_text_model: str | None = None,
) -> ServerConfig:
    return ServerConfig(
        app_name="test",
        app_version="0.2.0-rc1",
        environment="test",
        provider=provider,
        max_image_mb=10,
        openai_compatible_base_url=openai_compatible_base_url,
        openai_compatible_api_key=openai_compatible_api_key,
        openai_compatible_model=openai_compatible_model,
        openai_compatible_text_model=openai_compatible_text_model,
    )


def test_create_translation_provider_returns_mock_provider():
    provider = create_translation_provider(make_config("mock"))

    assert isinstance(provider, MockTranslationProvider)


def test_create_translation_provider_returns_openai_compatible_provider():
    provider = create_translation_provider(
        make_config(
            "openai_compatible",
            openai_compatible_base_url="http://127.0.0.1:8317/v1",
            openai_compatible_api_key="local-reverse-key",
            openai_compatible_model="local-vision-model",
            openai_compatible_text_model="local-text-model",
        )
    )

    assert isinstance(provider, OpenAICompatibleTranslationProvider)
    assert provider._config.text_model == "local-text-model"


def test_create_translation_provider_treats_cpamc_as_openai_compatible_alias():
    provider = create_translation_provider(
        make_config(
            "cpamc",
            openai_compatible_base_url="http://127.0.0.1:8317/v1",
            openai_compatible_api_key="local-reverse-key",
            openai_compatible_model="local-vision-model",
        )
    )

    assert isinstance(provider, OpenAICompatibleTranslationProvider)


def test_create_translation_provider_requires_openai_compatible_config():
    try:
        create_translation_provider(make_config("openai_compatible"))
    except ValueError as exc:
        message = str(exc)
        assert (
            "OpenAI-compatible provider requires missing configuration"
            in message
        )
        assert "OPENAI_COMPATIBLE_BASE_URL" in message
        assert "OPENAI_COMPATIBLE_MODEL" in message
    else:
        raise AssertionError("Expected missing OpenAI-compatible configuration error")


def test_create_translation_provider_rejects_unsupported_provider():
    try:
        create_translation_provider(make_config("unknown"))
    except ValueError as exc:
        assert str(exc) == (
            "Unsupported translation provider: unknown. Supported providers: "
            "mock, openai_compatible, cpamc."
        )
    else:
        raise AssertionError("Expected unsupported provider error")
