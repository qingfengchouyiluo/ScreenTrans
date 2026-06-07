from __future__ import annotations

from client.app.single_instance import SingleInstanceLock


def test_single_instance_lock_blocks_second_client_until_released(tmp_path):
    lock_path = tmp_path / "screentrans-client.lock"
    first = SingleInstanceLock(lock_path)
    second = SingleInstanceLock(lock_path)

    try:
        assert first.acquire() is True
        assert second.acquire() is False

        first.release()

        assert second.acquire() is True
    finally:
        first.release()
        second.release()
