from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QObject, QThread, Signal, Slot

from client.app.translation.client import TranslationResult


class TranslationTaskRunner(Protocol):
    def start(
        self,
        job: Callable[[], TranslationResult],
        on_success: Callable[[TranslationResult], None],
        on_error: Callable[[Exception], None],
    ) -> None: ...

    def cancel_current(self) -> bool: ...


class QtTranslationTaskRunner(QObject):
    _succeeded = Signal(int, object)
    _failed = Signal(int, object)

    def __init__(self) -> None:
        super().__init__()
        self._next_task_id = 0
        self._callbacks: dict[
            int,
            tuple[
                Callable[[TranslationResult], None],
                Callable[[Exception], None],
            ],
        ] = {}
        self._threads: dict[int, QThread] = {}
        self._workers: dict[int, _TranslationWorker] = {}
        self._current_task_id: int | None = None
        self._succeeded.connect(self._deliver_success)
        self._failed.connect(self._deliver_failure)

    def start(
        self,
        job: Callable[[], TranslationResult],
        on_success: Callable[[TranslationResult], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        task_id = self._next_task_id
        self._next_task_id += 1

        thread = QThread(self)
        worker = _TranslationWorker(task_id, job)
        worker.moveToThread(thread)

        self._callbacks[task_id] = (on_success, on_error)
        self._threads[task_id] = thread
        self._workers[task_id] = worker
        self._current_task_id = task_id

        thread.started.connect(worker.run)
        worker.succeeded.connect(self._succeeded)
        worker.failed.connect(self._failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(lambda task_id=task_id: self._cleanup(task_id))

        thread.start()

    def cancel_current(self) -> bool:
        task_id = self._current_task_id
        if task_id is None:
            return False

        removed = self._callbacks.pop(task_id, None) is not None
        if removed:
            self._current_task_id = None
        return removed

    @Slot(int, object)
    def _deliver_success(self, task_id: int, result: TranslationResult) -> None:
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks is None:
            return

        on_success, _on_error = callbacks
        on_success(result)

    @Slot(int, object)
    def _deliver_failure(self, task_id: int, exc: Exception) -> None:
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks is None:
            return

        _on_success, on_error = callbacks
        on_error(exc)

    def _cleanup(self, task_id: int) -> None:
        self._threads.pop(task_id, None)
        self._workers.pop(task_id, None)
        if self._current_task_id == task_id:
            self._current_task_id = None


class _TranslationWorker(QObject):
    succeeded = Signal(int, object)
    failed = Signal(int, object)
    finished = Signal()

    def __init__(
        self,
        task_id: int,
        job: Callable[[], TranslationResult],
    ) -> None:
        super().__init__()
        self._task_id = task_id
        self._job = job

    @Slot()
    def run(self) -> None:
        try:
            result = self._job()
        except Exception as exc:
            self.failed.emit(self._task_id, exc)
        else:
            self.succeeded.emit(self._task_id, result)
        finally:
            self.finished.emit()
