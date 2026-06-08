from __future__ import annotations

from collections.abc import Callable

from client.app.pinboard.pin_window import PinWindow
from client.app.screenshot.capture import CapturedScreenshot


class PinManager:
    def __init__(
        self,
        window_factory: Callable[
            [CapturedScreenshot, CapturedScreenshot | None], object
        ]
        | None = None,
        message_sink: Callable[[str], None] | None = None,
    ) -> None:
        if window_factory is None:
            self._window_factory = lambda screenshot, alternate_screenshot=None: PinWindow(
                screenshot,
                alternate_screenshot,
                message_sink=message_sink,
            )
        else:
            self._window_factory = window_factory
        self._windows: list[object] = []

    @property
    def windows(self) -> list[object]:
        return list(self._windows)

    def pin(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> object:
        if self._windows:
            window = self._windows[-1]
            set_images = getattr(window, "set_images", None)
            if set_images is not None:
                set_images(screenshot, alternate_screenshot)
                self._show_window(window)
                return window

        window = self._window_factory(screenshot, alternate_screenshot)
        self._windows.append(window)
        self._connect_cleanup(window)
        self._show_window(window)
        return window

    def _show_window(self, window: object) -> None:
        window.show()
        window.raise_()
        window.activateWindow()

    def _connect_cleanup(self, window: object) -> None:
        destroyed = getattr(window, "destroyed", None)
        if destroyed is not None:
            destroyed.connect(lambda *args, pinned=window: self._remove_window(pinned))

    def close_all(self) -> None:
        for window in list(self._windows):
            close = getattr(window, "close", None)
            if close is not None:
                close()

        self._windows.clear()

    def _remove_window(self, window: object) -> None:
        if window in self._windows:
            self._windows.remove(window)
