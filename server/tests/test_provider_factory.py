from __future__ import annotations

from server.app.config import ServerConfig
from server.app.providers.factory import create_translation_provider
from server.app.providers.mock_provider import MockTranslationProvider


def make_config(provider: str = "mock") -> ServerConfig:
    return ServerConfig(
        app_name="test",
        app_version="0.1.0",
        environment="test",
        provider=provider,
        max_image_mb=10,
    )


def test_create_translation_provider_returns_mock_provider():
    provider = create_translation_provider(make_config("mock"))

    assert isinstance(provider, MockTranslationProvider)


def test_create_translation_provider_rejects_unsupported_provider():
    try:
        create_translation_provider(make_config("unknown"))
    except ValueError as exc:
        assert str(exc) == (
            "Unsupported translation provider: unknown. Supported providers: mock."
        )
    else:
        raise AssertionError("Expected unsupported provider error")

