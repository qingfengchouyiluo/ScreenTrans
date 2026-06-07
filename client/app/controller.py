from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Protocol

from client.app.hotkeys import HotkeyAction, describe_hotkey_action
from client.app.screenshot.capture import CapturedScreenshot, ScreenCapture, ScreenRegion
from client.app.state import ClientState
from client.app.translation.client import ScreenshotTranslationClient, TranslationResult
from client.app.translation.renderer import TranslationRenderer
from client.app.translation.worker import TranslationTaskRunner


logger = logging.getLogger(__name__)


class ManualSelectionSession(Protocol):
    def start(
        self,
        on_selected: Callable[[ScreenRegion], None],
        on_cancelled: Callable[[], None],
    ) -> None: ...


class ScreenshotPinManager(Protocol):
    def pin(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> object: ...


class ScreenshotPreviewManager(Protocol):
    def show(self, screenshot: CapturedScreenshot) -> object: ...


class ClientController:
    def __init__(
        self,
        state: ClientState,
        message_sink: Callable[[str], None],
        status_sink: Callable[[str], None],
        selection_factory: Callable[[], ManualSelectionSession],
        screen_capture: ScreenCapture,
        pin_manager: ScreenshotPinManager,
        preview_manager: ScreenshotPreviewManager,
        translation_client: ScreenshotTranslationClient,
        translation_renderer: TranslationRenderer,
        translation_task_runner: TranslationTaskRunner,
        target_language: str,
        client_version: str,
        translation_result_sink: Callable[[TranslationResult], None] | None = None,
    ) -> None:
        self._state = state
        self._message_sink = message_sink
        self._status_sink = status_sink
        self._selection_factory = selection_factory
        self._screen_capture = screen_capture
        self._pin_manager = pin_manager
        self._preview_manager = preview_manager
        self._translation_client = translation_client
        self._translation_renderer = translation_renderer
        self._translation_task_runner = translation_task_runner
        self._target_language = target_language
        self._client_version = client_version
        self._translation_result_sink = translation_result_sink
        self._active_selection: ManualSelectionSession | None = None
        self._translation_in_progress = False

    def set_target_language(self, target_language: str) -> None:
        self._target_language = target_language
        self._log(f"Target language set to {target_language}.")

    def handle_hotkey_action(self, action: HotkeyAction) -> None:
        message = describe_hotkey_action(action)
        self._set_status(message)
        self._log(message)

        if action is HotkeyAction.CAPTURE:
            self._start_capture_selection()
        elif action is HotkeyAction.PIN:
            self._pin_latest_screenshot()
        elif action is HotkeyAction.TRANSLATE:
            self._translate_latest_screenshot()

    def _start_capture_selection(self) -> None:
        if self._active_selection is not None:
            self._log("Screenshot selection is already active.")
            return

        self._log("Drag to select a screenshot region. Press Esc to cancel.")
        session = self._selection_factory()
        self._active_selection = session
        session.start(self._capture_selected_region, self._cancel_capture_selection)

    def _capture_selected_region(self, region: ScreenRegion) -> None:
        try:
            screenshot = self._screen_capture.capture(region)
        except Exception as exc:
            logger.exception("Screenshot capture failed")
            self._clear_active_selection()
            self._set_status("Screenshot capture failed.")
            self._log(f"Screenshot capture failed: {exc}")
            return

        self._state.latest_screenshot = screenshot
        self._clear_active_selection()
        message = self._format_captured_message(screenshot)
        self._set_status(message)
        self._log(message)
        self._show_capture_preview(screenshot)

    def _cancel_capture_selection(self) -> None:
        self._clear_active_selection()
        self._set_status("Screenshot selection cancelled.")
        self._log("Screenshot selection cancelled.")

    def _pin_latest_screenshot(self) -> None:
        screenshot = self._state.latest_screenshot
        if screenshot is None:
            message = "No screenshot available to pin. Press F1 first."
            self._set_status(message)
            self._log(message)
            return

        try:
            self._pin_manager.pin(screenshot)
        except Exception as exc:
            logger.exception("Pin window creation failed")
            self._set_status("Pin window creation failed.")
            self._log(f"Pin window creation failed: {exc}")
            return

        message = f"Pinned screenshot: {screenshot.width} x {screenshot.height} px."
        self._set_status(message)
        self._log(message)

    def _show_capture_preview(self, screenshot: CapturedScreenshot) -> None:
        try:
            self._preview_manager.show(screenshot)
        except Exception as exc:
            logger.exception("Screenshot preview failed")
            self._log(f"Screenshot preview failed: {exc}")
            return

        self._log("Screenshot preview shown. Press F2 to pin or Esc to close preview.")

    def _translate_latest_screenshot(self) -> None:
        screenshot = self._state.latest_screenshot
        if screenshot is None:
            message = "No screenshot available to translate. Press F1 first."
            self._set_status(message)
            self._log(message)
            return

        if self._translation_in_progress:
            message = "Translation is already running."
            self._set_status(message)
            self._log(message)
            return

        self._translation_in_progress = True
        self._set_status("正在翻译...")
        self._log("正在翻译...")

        def run_translation() -> TranslationResult:
            return self._translation_client.translate_image(
                screenshot=screenshot,
                target_language=self._target_language,
                client_version=self._client_version,
            )

        try:
            self._translation_task_runner.start(
                run_translation,
                lambda result: self._handle_translation_success(screenshot, result),
                self._handle_translation_failure,
            )
        except Exception as exc:
            self._translation_in_progress = False
            logger.exception("Translation task failed to start")
            self._set_status("Translation task failed to start.")
            self._log(f"Translation task failed to start: {exc}")
            return

    def _handle_translation_success(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> None:
        try:
            self._record_translation_result(screenshot, result)
        finally:
            self._translation_in_progress = False

    def _record_translation_result(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> None:
        self._state.latest_translation_request_id = result.request_id
        if self._translation_result_sink is not None:
            self._translation_result_sink(result)

        summary = self._format_translation_summary(result)
        self._set_status(summary)
        self._log(summary)
        for block in result.blocks:
            self._log(
                f"Block {block.id}: bbox={block.bbox}, "
                f"translated_text={block.translated_text}"
            )

        try:
            translated_screenshot = self._translation_renderer.render(screenshot, result)
            self._pin_manager.pin(
                translated_screenshot,
                alternate_screenshot=screenshot,
            )
        except Exception as exc:
            logger.exception("Translated screenshot rendering failed")
            self._set_status("Translated screenshot rendering failed.")
            self._log(f"Translated screenshot rendering failed: {exc}")
            return

        self._state.latest_translated_screenshot = translated_screenshot
        pinned_message = (
            f"Translated screenshot pinned: "
            f"{translated_screenshot.width} x {translated_screenshot.height} px."
        )
        self._set_status(pinned_message)
        self._log(pinned_message)
        self._log("Translation request completed.")

    def _handle_translation_failure(self, exc: Exception) -> None:
        self._translation_in_progress = False
        logger.error("Translation request failed: %s", exc)
        self._set_status("Translation request failed.")
        self._log(f"Translation request failed: {self._format_exception(exc)}")

    def _clear_active_selection(self) -> None:
        self._active_selection = None

    def _set_status(self, message: str) -> None:
        self._status_sink(message)

    def _log(self, message: str) -> None:
        self._message_sink(message)

    @staticmethod
    def _format_captured_message(screenshot: CapturedScreenshot) -> str:
        return f"Screenshot captured: {screenshot.width} x {screenshot.height} px."

    @staticmethod
    def _format_translation_summary(result: TranslationResult) -> str:
        return (
            f"Translation result: {result.request_id}, "
            f"{result.image_width} x {result.image_height} px, "
            f"{len(result.blocks)} block(s)."
        )

    @staticmethod
    def _format_exception(exc: Exception) -> str:
        message = str(exc).strip()
        if message:
            return message
        return exc.__class__.__name__
