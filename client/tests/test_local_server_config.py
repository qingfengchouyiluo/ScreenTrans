from __future__ import annotations

import sys

from shared.local_server_config import (
    LocalServerConfig,
    default_local_server_config_path,
    load_local_server_config,
    save_local_server_config,
    user_local_server_config_path,
)


def test_save_and_load_openai_compatible_local_server_config(tmp_path):
    path = tmp_path / "server.local.ps1"

    save_local_server_config(
        path,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="test-key-with-'quote",
            model="test-vision-model",
            text_model="test-text-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
        ),
    )

    loaded = load_local_server_config(path)

    assert loaded == LocalServerConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8317/v1",
        api_key="test-key-with-'quote",
        model="test-vision-model",
        text_model="test-text-model",
        text_timeout_seconds=18.5,
        text_retry_enabled=True,
    )


def test_load_missing_local_server_config_defaults_to_mock(tmp_path):
    loaded = load_local_server_config(tmp_path / "missing.ps1")

    assert loaded.provider == "mock"
    assert loaded.base_url == ""
    assert loaded.api_key == ""
    assert loaded.model == ""
    assert loaded.text_model == ""
    assert loaded.text_timeout_seconds == 30.0
    assert loaded.text_retry_enabled is False


def test_complete_openai_compatible_fields_promote_mock_provider(tmp_path):
    path = tmp_path / "server.local.ps1"

    save_local_server_config(
        path,
        LocalServerConfig(
            provider="mock",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-key",
            model="vision-model",
        ),
    )

    loaded = load_local_server_config(path)

    assert loaded.provider == "openai_compatible"
    assert "TRANSLATION_PROVIDER = 'openai_compatible'" in path.read_text(
        encoding="utf-8"
    )


def test_load_local_server_config_tolerates_multiline_single_quoted_values(tmp_path):
    path = tmp_path / "server.local.ps1"
    path.write_text(
        "\n".join(
            [
                "$env:TRANSLATION_PROVIDER = 'openai_compatible'",
                "$env:OPENAI_COMPATIBLE_BASE_URL = '",
                "http://127.0.0.1:8317/v1",
                "'",
                "$env:OPENAI_COMPATIBLE_API_KEY = '",
                "local-file-key",
                "'",
                "$env:OPENAI_COMPATIBLE_MODEL = '",
                "local-vision-model",
                "'",
                "$env:OPENAI_COMPATIBLE_TEXT_MODEL = '",
                "local-text-model",
                "'",
                "$env:OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS = '22'",
                "$env:OPENAI_COMPATIBLE_TEXT_RETRY = 'true'",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    loaded = load_local_server_config(path)

    assert loaded == LocalServerConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8317/v1",
        api_key="local-file-key",
        model="local-vision-model",
        text_model="local-text-model",
        text_timeout_seconds=22.0,
        text_retry_enabled=True,
    )


def test_default_local_server_config_path_uses_appdata_when_frozen(
    tmp_path,
    monkeypatch,
):
    executable = tmp_path / "package" / "ScreenTrans.exe"
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    path = default_local_server_config_path()

    assert path == appdata / "ScreenTrans" / "server.local.ps1"
    assert user_local_server_config_path() == path


def test_default_local_server_config_path_migrates_legacy_portable_config(
    tmp_path,
    monkeypatch,
):
    executable = tmp_path / "package" / "ScreenTrans.exe"
    appdata = tmp_path / "appdata"
    legacy = tmp_path / "package" / "scripts" / "server.local.ps1"
    save_local_server_config(
        legacy,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="legacy-key",
            model="legacy-model",
        ),
    )
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    path = default_local_server_config_path()

    assert path == appdata / "ScreenTrans" / "server.local.ps1"
    assert load_local_server_config(path).api_key == "legacy-key"
    assert load_local_server_config(path).model == "legacy-model"
