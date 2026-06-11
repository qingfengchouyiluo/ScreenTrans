from __future__ import annotations

import time

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from client.app.translation.client import TranslationResult
from client.app.translation.worker import QtTranslationTaskRunner


def test_qt_translation_task_runner_delivers_success_callback():
    _app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    runner = QtTranslationTaskRunner()
    results: list[TranslationResult] = []
    errors: list[Exception] = []

    def job() -> TranslationResult:
        return TranslationResult(
            request_id="mock_123",
            source_language="auto",
            target_language="zh-CN",
            image_width=120,
            image_height=80,
            blocks=[],
        )

    def on_success(result: TranslationResult) -> None:
        results.append(result)
        QTimer.singleShot(50, loop.quit)

    def on_error(exc: Exception) -> None:
        errors.append(exc)
        QTimer.singleShot(50, loop.quit)

    runner.start(job, on_success, on_error)
    QTimer.singleShot(2000, loop.quit)

    loop.exec()

    assert errors == []
    assert [result.request_id for result in results] == ["mock_123"]


def test_qt_translation_task_runner_delivers_generic_object_callback():
    _app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    runner = QtTranslationTaskRunner()
    results: list[dict[str, object]] = []
    errors: list[Exception] = []

    def job() -> dict[str, object]:
        return {"ok": True, "message": "provider check"}

    def on_success(result: dict[str, object]) -> None:
        results.append(result)
        QTimer.singleShot(50, loop.quit)

    def on_error(exc: Exception) -> None:
        errors.append(exc)
        QTimer.singleShot(50, loop.quit)

    runner.start(job, on_success, on_error)
    QTimer.singleShot(2000, loop.quit)

    loop.exec()

    assert errors == []
    assert results == [{"ok": True, "message": "provider check"}]


def test_qt_translation_task_runner_cancel_current_drops_callback():
    _app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    runner = QtTranslationTaskRunner()
    results: list[TranslationResult] = []
    errors: list[Exception] = []

    def job() -> TranslationResult:
        time.sleep(0.05)
        return TranslationResult(
            request_id="mock_123",
            source_language="auto",
            target_language="zh-CN",
            image_width=120,
            image_height=80,
            blocks=[],
        )

    def on_success(result: TranslationResult) -> None:
        results.append(result)
        loop.quit()

    def on_error(exc: Exception) -> None:
        errors.append(exc)
        loop.quit()

    runner.start(job, on_success, on_error)
    assert runner.cancel_current() is True
    QTimer.singleShot(300, loop.quit)

    loop.exec()

    assert results == []
    assert errors == []
