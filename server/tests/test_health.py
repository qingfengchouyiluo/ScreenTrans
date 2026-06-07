from __future__ import annotations

from fastapi.testclient import TestClient

from server.app.main import create_app


def test_health_endpoint_returns_backend_status():
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["provider"] == "mock"

