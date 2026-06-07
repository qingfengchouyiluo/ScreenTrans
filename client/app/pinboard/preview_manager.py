from __future__ import annotations

from collections.abc import Callable

from client.app.pinboard.pin_window import PinWindow
from client.app.screenshot.capture import CapturedScreenshot


class PreviewManager:
    def __init__(
        self,
        window_factory: Callable[[CapturedScreenshot], object] | None = None,
    ) -> None:
        self._window_factory = window_factory or (
            lambda screenshot: PinWindow(
                screenshot,
                title="Screenshot Preview",
                tooltip="Preview of latest capture. Drag to move. Press F2 to pin, or press Esc/right-click to close.",
            )
        )
        self._window: object | None = None

    @property
    def window(self) -> object | None:
        return self._window

    def show(self, screenshot: CapturedScreenshot) -> object:
        self.close()
        window = self._window_factory(screenshot)
        self._window = window
        self._connect_cleanup(window)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def close(self) -> None:
        window = self._window
        if window is None:
            return

        self._window = None
        close = getattr(window, "close", None)
        if close is not None:
            close()

    def _connect_cleanup(self, window: object) -> None:
        destroyed = getattr(window, "destroyed", None)
        if destroyed is not None:
            destroyed.connect(lambda *args, preview=window: self._clear_if_current(preview))

    def _clear_if_current(self, window: object) -> None:
        if self._window is window:
            self._window = None
