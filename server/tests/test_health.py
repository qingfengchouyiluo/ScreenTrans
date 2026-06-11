from __future__ import annotations

from fastapi.testclient import TestClient

from server.app.main import create_app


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
                app_version="0.1.0",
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
