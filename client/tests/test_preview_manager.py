from __future__ import annotations

from client.app.pinboard.preview_manager import PreviewManager
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


class FakePreviewWindow:
    def __init__(self, screenshot: CapturedScreenshot) -> None:
        self.screenshot = screenshot
        self.shown = False
        self.closed = False
        self.raise_count = 0
        self.activate_count = 0

    def show(self) -> None:
        self.shown = True

    def raise_(self) -> None:
        self.raise_count += 1

    def activateWindow(self) -> None:
        self.activate_count += 1

    def close(self) -> None:
        self.closed = True


def make_screenshot(width: int = 80, height: int = 60) -> CapturedScreenshot:
    return CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=width, height=height),
        width=width,
        height=height,
        png_bytes=b"png",
    )


def test_preview_manager_replaces_previous_preview_window():
    created: list[FakePreviewWindow] = []

    def window_factory(screenshot):
        window = FakePreviewWindow(screenshot)
        created.append(window)
        return window

    manager = PreviewManager(window_factory=window_factory)
    first = manager.show(make_screenshot())
    second = manager.show(make_screenshot(120, 90))

    assert first.closed is True
    assert second is created[1]
    assert second.shown is True
    assert second.raise_count == 1
    assert second.activate_count == 1
    assert manager.window is second


def test_preview_manager_can_close_active_preview():
    manager = PreviewManager(window_factory=FakePreviewWindow)
    window = manager.show(make_screenshot())

    manager.close()

    assert window.closed is True
    assert manager.window is None
