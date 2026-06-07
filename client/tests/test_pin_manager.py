from __future__ import annotations

from client.app.pinboard.pin_manager import PinManager
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


class FakePinWindow:
    def __init__(self, screenshot: CapturedScreenshot) -> None:
        self.screenshot = screenshot
        self.shown = False
        self.raise_count = 0
        self.activate_count = 0

    def show(self) -> None:
        self.shown = True

    def raise_(self) -> None:
        self.raise_count += 1

    def activateWindow(self) -> None:
        self.activate_count += 1


def test_pin_manager_creates_shows_and_tracks_pin_window():
    created: list[FakePinWindow] = []

    def window_factory(screenshot):
        window = FakePinWindow(screenshot)
        created.append(window)
        return window

    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"png",
    )
    manager = PinManager(window_factory=window_factory)

    window = manager.pin(screenshot)

    assert window is created[0]
    assert window.screenshot is screenshot
    assert window.shown is True
    assert window.raise_count == 1
    assert window.activate_count == 1
    assert manager.windows == [window]

