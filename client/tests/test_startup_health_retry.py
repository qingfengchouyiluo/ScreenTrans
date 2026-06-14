from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "client" / "app" / "main.py"


def test_client_startup_retries_backend_health_after_fast_launch():
    content = MAIN.read_text(encoding="utf-8")

    assert "STARTUP_BACKEND_HEALTH_RETRY_COUNT" in content
    assert "STARTUP_BACKEND_HEALTH_RETRY_INTERVAL_MS" in content
    assert "refresh_backend_health_with_startup_retry" in content
    assert "QTimer.singleShot(" in content
    assert "STARTUP_BACKEND_HEALTH_RETRY_INTERVAL_MS" in content
    assert "QTimer.singleShot(0, refresh_backend_health_with_startup_retry)" in content
