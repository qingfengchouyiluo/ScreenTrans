from __future__ import annotations

from client.app.controller import ClientController
from client.app.hotkeys import HotkeyAction
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.state import ClientState


class FakeSelectionSession:
    def __init__(self) -> None:
        self.on_selected = None
        self.on_cancelled = None
        self.started = False

    def start(self, on_selected, on_cancelled) -> None:
        self.on_selected = on_selected
        self.on_cancelled = on_cancelled
        self.started = True


class FakeCapture:
    def __init__(self) -> None:
        self.captured_region = None

    def capture(self, region: ScreenRegion) -> CapturedScreenshot:
        self.captured_region = region
        return CapturedScreenshot(
            region=region,
            width=region.width,
            height=region.height,
            png_bytes=b"png",
        )


def test_capture_hotkey_starts_selection_and_stores_screenshot():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    session = FakeSelectionSession()
    capture = FakeCapture()
    controller = ClientController(
        state=state,
        message_sink=messages.append,
        status_sink=statuses.append,
        selection_factory=lambda: session,
        screen_capture=capture,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert session.started is True
    assert capture.captured_region == ScreenRegion(x=10, y=20, width=300, height=120)
    assert state.latest_screenshot is not None
    assert state.latest_screenshot.width == 300
    assert state.latest_screenshot.height == 120
    assert statuses[-1] == "Screenshot captured: 300 x 120 px."
    assert messages[-1] == "Screenshot captured: 300 x 120 px."


def test_capture_cancel_logs_without_screenshot():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    controller = ClientController(
        state=state,
        message_sink=messages.append,
        status_sink=lambda message: None,
        selection_factory=lambda: session,
        screen_capture=FakeCapture(),
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_cancelled()

    assert state.latest_screenshot is None
    assert messages[-1] == "Screenshot selection cancelled."

