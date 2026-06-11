from __future__ import annotations

from fastapi.testclient import TestClient

from shared.local_server_config import LocalServerConfig, save_local_server_config
from server.app.config import ServerConfig
from server.app.main import create_app


def make_server_config(provider: str = "mock") -> ServerConfig:
    return ServerConfig(
        app_name="ScreenTrans API",
        app_version="0.2.0-rc1",
        environment="test",
        provider=provider,
        max_image_mb=10,
    )


def test_health_endpoint_returns_backend_status():
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["provider"] == "mock"
    assert response.json()["real_api"] is False
    assert response.json()["provider_configured"] is True
    assert response.json()["openai_compatible_base_url"] == ""
    assert response.json()["openai_compatible_model"] == ""
    assert response.json()["openai_compatible_text_model"] == ""
    assert response.json()["openai_compatible_effective_text_model"] == ""
    assert response.json()["openai_compatible_text_timeout_seconds"] == 30.0
    assert response.json()["openai_compatible_text_retry_enabled"] is False


def test_reload_config_endpoint_rebuilds_provider_from_local_config_without_key(
    tmp_path,
):
    local_config_path = tmp_path / "server.local.ps1"
    save_local_server_config(
        local_config_path,
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-secret-key",
            model="local-vision-model",
            text_model="local-text-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
        ),
    )
    client = TestClient(
        create_app(
            make_server_config(),
            local_config_path=local_config_path,
        )
    )

    response = client.post("/health/reload-config")
    payload = response.json()
    health_payload = client.get("/health").json()

    assert response.status_code == 200
    assert payload["status"] == "reloaded"
    assert payload["provider"] == "openai_compatible"
    assert payload["real_api"] is True
    assert payload["provider_configured"] is True
    assert "api_key" not in payload
    assert "local-secret-key" not in response.text
    assert health_payload["provider"] == "openai_compatible"
    assert health_payload["openai_compatible_base_url"] == "http://127.0.0.1:8317/v1"
    assert health_payload["openai_compatible_model"] == "local-vision-model"
    assert health_payload["openai_compatible_text_model"] == "local-text-model"
    assert health_payload["openai_compatible_text_timeout_seconds"] == 18.5
    assert health_payload["openai_compatible_text_retry_enabled"] is True


def test_provider_check_endpoint_returns_mock_status_without_api_key():
    client = TestClient(create_app())

    response = client.get("/health/provider-check")
    payload = response.json()

    assert response.status_code == 200
    assert payload["ok"] is True
    assert payload["provider"] == "mock"
    assert payload["real_api"] is False
    assert payload["model"] == "mock"
    assert payload["error_type"] is None
    assert "api_key" not in payload


def test_provider_check_endpoint_uses_provider_diagnostic_without_secret():
    app = create_app()
    app.state.translation_provider = FakeProviderCheck()
    client = TestClient(app)

    response = client.get("/health/provider-check")
    payload = response.json()

    assert response.status_code == 200
    assert payload["ok"] is False
    assert payload["provider"] == "openai_compatible"
    assert payload["model"] == "local-text-model"
    assert payload["message"] == "Base URL 无法连接"
    assert "api_key" not in payload
    assert "secret-key" not in response.text


def test_health_endpoint_returns_openai_compatible_metadata_without_api_key():
    from server.app.config import ServerConfig

    client = TestClient(
        create_app(
            ServerConfig(
                app_name="ScreenTrans API",
                app_version="0.2.0-rc1",
                environment="test",
                provider="openai_compatible",
                max_image_mb=10,
                openai_compatible_base_url="http://127.0.0.1:8317/v1",
                openai_compatible_api_key="local-file-key",
                openai_compatible_model="local-file-model",
                openai_compatible_text_model="local-text-model",
                openai_compatible_text_timeout_seconds=18.5,
                openai_compatible_text_retry_enabled=True,
            )
        )
    )

    response = client.get("/health")
    payload = response.json()

    assert response.status_code == 200
    assert payload["provider"] == "openai_compatible"
    assert payload["real_api"] is True
    assert payload["provider_configured"] is True
    assert payload["openai_compatible_base_url"] == "http://127.0.0.1:8317/v1"
    assert payload["openai_compatible_model"] == "local-file-model"
    assert payload["openai_compatible_text_model"] == "local-text-model"
    assert payload["openai_compatible_effective_text_model"] == "local-text-model"
    assert payload["openai_compatible_text_timeout_seconds"] == 18.5
    assert payload["openai_compatible_text_retry_enabled"] is True
    assert "api_key" not in payload


class FakeProviderCheck:
    def check_connection(self) -> dict[str, object]:
        return {
            "ok": False,
            "provider": "openai_compatible",
            "real_api": True,
            "base_url": "http://127.0.0.1:8317/v1",
            "model": "local-text-model",
            "elapsed_ms": 12,
            "message": "Base URL 无法连接",
            "error_type": "connection",
            "debug_secret": "secret-key",
        }
