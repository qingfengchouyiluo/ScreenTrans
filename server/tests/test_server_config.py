from __future__ import annotations

from server.app.config import load_config


def test_load_config_defaults_to_mock_provider(monkeypatch):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.delenv("SCREENSHOT_TRANSLATOR_PROVIDER", raising=False)

    config = load_config()

    assert config.provider == "mock"


def test_load_config_reads_translation_provider_env(monkeypatch):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "mock")
    monkeypatch.setenv("SCREENSHOT_TRANSLATOR_PROVIDER", "legacy")

    config = load_config()

    assert config.provider == "mock"


def test_load_config_falls_back_to_legacy_provider_env(monkeypatch):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.setenv("SCREENSHOT_TRANSLATOR_PROVIDER", "mock")

    config = load_config()

    assert config.provider == "mock"
