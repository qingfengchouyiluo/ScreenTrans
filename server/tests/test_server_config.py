from __future__ import annotations

from shared.local_server_config import LocalServerConfig, save_local_server_config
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


def test_load_config_reads_openai_compatible_provider_env(monkeypatch):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "openai_compatible")
    monkeypatch.setenv(
        "OPENAI_COMPATIBLE_BASE_URL",
        "http://127.0.0.1:8317/v1",
    )
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "local-reverse-key")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "local-vision-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TEXT_MODEL", "local-text-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TEXT_RETRY", "true")

    config = load_config()

    assert config.provider == "openai_compatible"
    assert config.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert config.openai_compatible_api_key == "local-reverse-key"
    assert config.openai_compatible_model == "local-vision-model"
    assert config.openai_compatible_text_model == "local-text-model"
    assert config.openai_compatible_text_timeout_seconds == 12.5
    assert config.openai_compatible_text_retry_enabled is True


def test_load_config_reads_cpamc_alias_env(monkeypatch):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "openai_compatible")
    monkeypatch.delenv("OPENAI_COMPATIBLE_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_BASE_URL", raising=False)
    monkeypatch.delenv("CPAMC_API_KEY", raising=False)
    monkeypatch.delenv("CPAMC_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_TEXT_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_TEXT_MODEL", raising=False)
    monkeypatch.setenv("CPAMC_BASE_URL", "http://127.0.0.1:8317/v1")
    monkeypatch.setenv("CPAMC_API_KEY", "cpamc-key")
    monkeypatch.setenv("CPAMC_MODEL", "cpamc-vision-model")
    monkeypatch.setenv("CPAMC_TEXT_MODEL", "cpamc-text-model")

    config = load_config()

    assert config.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert config.openai_compatible_api_key == "cpamc-key"
    assert config.openai_compatible_model == "cpamc-vision-model"
    assert config.openai_compatible_text_model == "cpamc-text-model"


def test_load_config_reads_standard_openai_alias_env(monkeypatch):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "openai_compatible")
    monkeypatch.delenv("OPENAI_COMPATIBLE_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_BASE_URL", raising=False)
    monkeypatch.delenv("CPAMC_API_KEY", raising=False)
    monkeypatch.delenv("CPAMC_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_TEXT_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_TEXT_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-compatible-key")
    monkeypatch.setenv("OPENAI_MODEL", "openai-compatible-vision-model")
    monkeypatch.setenv("OPENAI_TEXT_MODEL", "openai-compatible-text-model")

    config = load_config()

    assert config.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert config.openai_compatible_api_key == "openai-compatible-key"
    assert config.openai_compatible_model == "openai-compatible-vision-model"
    assert config.openai_compatible_text_model == "openai-compatible-text-model"


def test_load_config_reads_local_server_config_when_env_is_missing(
    tmp_path,
    monkeypatch,
):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.delenv("SCREENSHOT_TRANSLATOR_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_BASE_URL", raising=False)
    monkeypatch.delenv("CPAMC_API_KEY", raising=False)
    monkeypatch.delenv("CPAMC_MODEL", raising=False)
    monkeypatch.delenv("CPAMC_TEXT_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_TEXT_MODEL", raising=False)
    local_config_path = tmp_path / "server.local.ps1"
    save_local_server_config(
        local_config_path,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-file-key",
            model="local-file-model",
            text_model="local-text-file-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
        ),
    )

    config = load_config(local_config_path=local_config_path)

    assert config.provider == "openai_compatible"
    assert config.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert config.openai_compatible_api_key == "local-file-key"
    assert config.openai_compatible_model == "local-file-model"
    assert config.openai_compatible_text_model == "local-text-file-model"
    assert config.openai_compatible_text_timeout_seconds == 18.5
    assert config.openai_compatible_text_retry_enabled is True


def test_load_config_prefers_env_over_local_server_config(tmp_path, monkeypatch):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "mock")
    local_config_path = tmp_path / "server.local.ps1"
    save_local_server_config(
        local_config_path,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-file-key",
            model="local-file-model",
        ),
    )

    config = load_config(local_config_path=local_config_path)

    assert config.provider == "mock"


def test_load_config_can_prefer_local_server_config_over_process_env(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("TRANSLATION_PROVIDER", "mock")
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "http://old.local/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "old-key")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "old-model")
    local_config_path = tmp_path / "server.local.ps1"
    save_local_server_config(
        local_config_path,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-file-key",
            model="local-file-model",
            text_model="local-text-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
        ),
    )

    config = load_config(
        local_config_path=local_config_path,
        prefer_local_config=True,
    )

    assert config.provider == "openai_compatible"
    assert config.openai_compatible_base_url == "http://127.0.0.1:8317/v1"
    assert config.openai_compatible_api_key == "local-file-key"
    assert config.openai_compatible_model == "local-file-model"
    assert config.openai_compatible_text_model == "local-text-model"
    assert config.openai_compatible_text_timeout_seconds == 18.5
    assert config.openai_compatible_text_retry_enabled is True
