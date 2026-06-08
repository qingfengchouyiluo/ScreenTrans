from __future__ import annotations

from client.app.pinboard.pin_manager import PinManager
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


class FakePinWindow:
    def __init__(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.screenshot = screenshot
        self.alternate_screenshot = alternate_screenshot
        self.shown = False
        self.raise_count = 0
        self.activate_count = 0
        self.closed = False
        self.update_count = 0

    def set_images(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.screenshot = screenshot
        self.alternate_screenshot = alternate_screenshot
        self.update_count += 1

    def show(self) -> None:
        self.shown = True

    def raise_(self) -> None:
        self.raise_count += 1

    def activateWindow(self) -> None:
        self.activate_count += 1

    def close(self) -> None:
        self.closed = True


def test_pin_manager_creates_shows_and_tracks_pin_window():
    created: list[FakePinWindow] = []

    def window_factory(screenshot, alternate_screenshot=None):
        window = FakePinWindow(screenshot, alternate_screenshot)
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


def test_pin_manager_passes_alternate_screenshot_to_window():
    created: list[FakePinWindow] = []

    def window_factory(screenshot, alternate_screenshot=None):
        window = FakePinWindow(screenshot, alternate_screenshot)
        created.append(window)
        return window

    original = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"original-png",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"translated-png",
    )
    manager = PinManager(window_factory=window_factory)

    window = manager.pin(translated, alternate_screenshot=original)

    assert window.screenshot is translated
    assert window.alternate_screenshot is original


def test_pin_manager_reuses_existing_pin_window_for_new_screenshot():
    created: list[FakePinWindow] = []

    def window_factory(screenshot, alternate_screenshot=None):
        window = FakePinWindow(screenshot, alternate_screenshot)
        created.append(window)
        return window

    first_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"first-png",
    )
    second_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=10, y=20, width=120, height=90),
        width=120,
        height=90,
        png_bytes=b"second-png",
    )
    manager = PinManager(window_factory=window_factory)

    first_window = manager.pin(first_screenshot)
    second_window = manager.pin(second_screenshot)

    assert first_window is second_window
    assert len(created) == 1
    assert first_window.screenshot is second_screenshot
    assert first_window.alternate_screenshot is None
    assert first_window.update_count == 1
    assert first_window.raise_count == 2
    assert first_window.activate_count == 2
    assert manager.windows == [first_window]


def test_pin_manager_reuses_existing_pin_window_for_translation_pair():
    created: list[FakePinWindow] = []

    def window_factory(screenshot, alternate_screenshot=None):
        window = FakePinWindow(screenshot, alternate_screenshot)
        created.append(window)
        return window

    original = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"original-png",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"translated-png",
    )
    manager = PinManager(window_factory=window_factory)

    window = manager.pin(original)
    translated_window = manager.pin(translated, alternate_screenshot=original)

    assert translated_window is window
    assert len(created) == 1
    assert window.screenshot is translated
    assert window.alternate_screenshot is original
    assert window.update_count == 1
    assert manager.windows == [window]


def test_pin_manager_closes_all_tracked_windows():
    created: list[FakePinWindow] = []

    def window_factory(screenshot, alternate_screenshot=None):
        window = FakePinWindow(screenshot, alternate_screenshot)
        created.append(window)
        return window

    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=60),
        width=80,
        height=60,
        png_bytes=b"png",
    )
    manager = PinManager(window_factory=window_factory)
    first = manager.pin(screenshot)
    second = manager.pin(screenshot)

    manager.close_all()

    assert first.closed is True
    assert second.closed is True
    assert manager.windows == []
