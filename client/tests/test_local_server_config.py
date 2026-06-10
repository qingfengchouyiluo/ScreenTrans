from __future__ import annotations

import sys

from shared.local_server_config import (
    LocalServerConfig,
    default_local_server_config_path,
    load_local_server_config,
    save_local_server_config,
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
        ),
    )

    loaded = load_local_server_config(path)

    assert loaded == LocalServerConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8317/v1",
        api_key="test-key-with-'quote",
        model="test-vision-model",
        text_model="test-text-model",
    )


def test_load_missing_local_server_config_defaults_to_mock(tmp_path):
    loaded = load_local_server_config(tmp_path / "missing.ps1")

    assert loaded.provider == "mock"
    assert loaded.base_url == ""
    assert loaded.api_key == ""
    assert loaded.model == ""
    assert loaded.text_model == ""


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
    )


def test_default_local_server_config_path_uses_executable_dir_when_frozen(
    tmp_path,
    monkeypatch,
):
    executable = tmp_path / "package" / "ScreenTrans.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    path = default_local_server_config_path()

    assert path == tmp_path / "package" / "scripts" / "server.local.ps1"
