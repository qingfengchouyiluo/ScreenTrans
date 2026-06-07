from __future__ import annotations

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
