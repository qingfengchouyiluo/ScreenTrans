from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Protocol

from client.app.hotkeys import HotkeyAction, describe_hotkey_action
from client.app.pinboard.pin_manager import PinManager
from client.app.screenshot.capture import CapturedScreenshot, ScreenCapture, ScreenRegion
from client.app.state import ClientState


logger = logging.getLogger(__name__)


class ManualSelectionSession(Protocol):
    def start(
        self,
        on_selected: Callable[[ScreenRegion], None],
        on_cancelled: Callable[[], None],
    ) -> None: ...


class ScreenshotPinManager(Protocol):
    def pin(self, screenshot: CapturedScreenshot) -> object: ...


class ClientController:
    def __init__(
        self,
        state: ClientState,
        message_sink: Callable[[str], None],
        status_sink: Callable[[str], None],
        selection_factory: Callable[[], ManualSelectionSession],
        screen_capture: ScreenCapture,
        pin_manager: ScreenshotPinManager,
    ) -> None:
        self._state = state
        self._message_sink = message_sink
        self._status_sink = status_sink
        self._selection_factory = selection_factory
        self._screen_capture = screen_capture
        self._pin_manager = pin_manager
        self._active_selection: ManualSelectionSession | None = None

    def handle_hotkey_action(self, action: HotkeyAction) -> None:
        message = describe_hotkey_action(action)
        self._set_status(message)
        self._log(message)

        if action is HotkeyAction.CAPTURE:
            self._start_capture_selection()
        elif action is HotkeyAction.PIN:
            self._pin_latest_screenshot()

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

    def _clear_active_selection(self) -> None:
        self._active_selection = None

    def _set_status(self, message: str) -> None:
        self._status_sink(message)

    def _log(self, message: str) -> None:
        self._message_sink(message)

    @staticmethod
    def _format_captured_message(screenshot: CapturedScreenshot) -> str:
        return f"Screenshot captured: {screenshot.width} x {screenshot.height} px."
