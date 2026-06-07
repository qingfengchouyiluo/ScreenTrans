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


class FakePinManager:
    def __init__(self) -> None:
        self.pinned_screenshots: list[CapturedScreenshot] = []

    def pin(self, screenshot: CapturedScreenshot) -> None:
        self.pinned_screenshots.append(screenshot)


def create_controller(
    state: ClientState,
    messages: list[str],
    statuses: list[str] | None = None,
    session: FakeSelectionSession | None = None,
    capture: FakeCapture | None = None,
    pin_manager: FakePinManager | None = None,
) -> ClientController:
    return ClientController(
        state=state,
        message_sink=messages.append,
        status_sink=(statuses if statuses is not None else []).append,
        selection_factory=lambda: session or FakeSelectionSession(),
        screen_capture=capture or FakeCapture(),
        pin_manager=pin_manager or FakePinManager(),
    )


def test_capture_hotkey_starts_selection_and_stores_screenshot():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    session = FakeSelectionSession()
    capture = FakeCapture()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        session=session,
        capture=capture,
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
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_cancelled()

    assert state.latest_screenshot is None
    assert messages[-1] == "Screenshot selection cancelled."


def test_pin_hotkey_without_screenshot_prompts_for_capture_first():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    pin_manager = FakePinManager()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        pin_manager=pin_manager,
    )

    controller.handle_hotkey_action(HotkeyAction.PIN)

    assert pin_manager.pinned_screenshots == []
    assert statuses[-1] == "No screenshot available to pin. Press F1 first."
    assert messages[-1] == "No screenshot available to pin. Press F1 first."


def test_pin_hotkey_pins_latest_screenshot():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=200, height=100),
        width=200,
        height=100,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    pin_manager = FakePinManager()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        pin_manager=pin_manager,
    )

    controller.handle_hotkey_action(HotkeyAction.PIN)

    assert pin_manager.pinned_screenshots == [screenshot]
    assert statuses[-1] == "Pinned screenshot: 200 x 100 px."
    assert messages[-1] == "Pinned screenshot: 200 x 100 px."
