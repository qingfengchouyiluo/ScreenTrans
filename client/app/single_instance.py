from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile


class SingleInstanceLock:
    def __init__(self, lock_path: Path | None = None) -> None:
        self.lock_path = lock_path or default_client_lock_path()
        self._lock: QLockFile | None = None

    def acquire(self) -> bool:
        if self._lock is not None:
            return True

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.lock_path))
        if not lock.tryLock(0):
            return False

        self._lock = lock
        return True

    def release(self) -> None:
        if self._lock is None:
            return

        self._lock.unlock()
        self._lock = None


def default_client_lock_path() -> Path:
    return Path(tempfile.gettempdir()) / "screentrans-client.lock"
