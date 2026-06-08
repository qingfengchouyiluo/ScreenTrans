from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from client.app.controller import ClientController
from client.app.hotkeys import HotkeyAction
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.state import ClientState
from client.app.translation.client import TranslationBlock, TranslationResult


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
        self.pinned_alternates: list[CapturedScreenshot | None] = []

    def pin(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.pinned_screenshots.append(screenshot)
        self.pinned_alternates.append(alternate_screenshot)


class FakePreviewManager:
    def __init__(self) -> None:
        self.previewed_screenshots: list[CapturedScreenshot] = []

    def show(self, screenshot: CapturedScreenshot) -> None:
        self.previewed_screenshots.append(screenshot)


class FakeTranslationRenderer:
    def __init__(self) -> None:
        self.calls: list[tuple[CapturedScreenshot, TranslationResult]] = []
        self.rendered_screenshot = CapturedScreenshot(
            region=ScreenRegion(x=3, y=4, width=120, height=80),
            width=120,
            height=80,
            png_bytes=b"translated-png",
        )

    def render(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> CapturedScreenshot:
        self.calls.append((screenshot, result))
        return self.rendered_screenshot


class FakeTranslationClient:
    def __init__(self) -> None:
        self.calls: list[tuple[CapturedScreenshot, str, str]] = []

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
    ) -> TranslationResult:
        self.calls.append((screenshot, target_language, client_version))
        return TranslationResult(
            request_id="mock_123",
            source_language="auto",
            target_language=target_language,
            image_width=screenshot.width,
            image_height=screenshot.height,
            blocks=[
                TranslationBlock(
                    id="block-1",
                    bbox=[10, 20, 80, 24],
                    source_text="Mock source text",
                    translated_text="Mock translated text",
                    confidence=0.99,
                )
            ],
        )


class QueuedTranslationTaskRunner:
    def __init__(self) -> None:
        self.jobs: list[
            tuple[
                Callable[[], TranslationResult],
                Callable[[TranslationResult], None],
                Callable[[Exception], None],
            ]
        ] = []

    def start(
        self,
        job: Callable[[], TranslationResult],
        on_success: Callable[[TranslationResult], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        self.jobs.append((job, on_success, on_error))

    def complete_next(self) -> None:
        job, on_success, _on_error = self.jobs.pop(0)
        on_success(job())

    def fail_next(self, exc: Exception) -> None:
        _job, _on_success, on_error = self.jobs.pop(0)
        on_error(exc)


class ImmediateTranslationTaskRunner:
    def start(
        self,
        job: Callable[[], TranslationResult],
        on_success: Callable[[TranslationResult], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        try:
            on_success(job())
        except Exception as exc:
            on_error(exc)


def create_controller(
    state: ClientState,
    messages: list[str],
    statuses: list[str] | None = None,
    session: FakeSelectionSession | None = None,
    capture: FakeCapture | None = None,
    pin_manager: FakePinManager | None = None,
    preview_manager: FakePreviewManager | None = None,
    translation_client: FakeTranslationClient | None = None,
    translation_renderer: FakeTranslationRenderer | None = None,
    translation_task_runner: QueuedTranslationTaskRunner
    | ImmediateTranslationTaskRunner
    | None = None,
    target_language: str = "zh-CN",
    client_version: str = "0.1.0",
    translation_result_sink: Callable[[TranslationResult], None] | None = None,
    state_changed_sink: Callable[[], None] | None = None,
    screenshot_save_path: Path | None = None,
) -> ClientController:
    return ClientController(
        state=state,
        message_sink=messages.append,
        status_sink=(statuses if statuses is not None else []).append,
        selection_factory=lambda: session or FakeSelectionSession(),
        screen_capture=capture or FakeCapture(),
        pin_manager=pin_manager or FakePinManager(),
        preview_manager=preview_manager or FakePreviewManager(),
        translation_client=translation_client or FakeTranslationClient(),
        translation_renderer=translation_renderer or FakeTranslationRenderer(),
        translation_task_runner=translation_task_runner
        or ImmediateTranslationTaskRunner(),
        target_language=target_language,
        client_version=client_version,
        translation_result_sink=translation_result_sink,
        state_changed_sink=state_changed_sink,
        screenshot_save_path=screenshot_save_path,
    )


def test_capture_hotkey_starts_selection_and_stores_screenshot():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    session = FakeSelectionSession()
    capture = FakeCapture()
    preview_manager = FakePreviewManager()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        session=session,
        capture=capture,
        preview_manager=preview_manager,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert session.started is True
    assert capture.captured_region == ScreenRegion(x=10, y=20, width=300, height=120)
    assert state.latest_screenshot is not None
    assert state.latest_screenshot.width == 300
    assert state.latest_screenshot.height == 120
    assert preview_manager.previewed_screenshots == [state.latest_screenshot]
    assert statuses[-1] == "截图完成：300 x 120 px。"
    assert messages[-2:] == [
        "截图完成：300 x 120 px。",
        "已显示截图预览。按 F2 贴图，或按 Esc 关闭预览。",
    ]


def test_capture_hotkey_notifies_state_changed_after_screenshot():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    notifications: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        state_changed_sink=lambda: notifications.append("changed"),
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert notifications == ["changed"]


def test_capture_hotkey_saves_latest_screenshot_to_configured_path(tmp_path):
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    screenshot_path = tmp_path / "latest-screenshot.png"
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        screenshot_save_path=screenshot_path,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert screenshot_path.read_bytes() == b"png"
    assert state.latest_screenshot_path == screenshot_path


def test_capture_hotkey_keeps_screenshot_when_local_save_fails(tmp_path):
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    invalid_screenshot_path = tmp_path / "blocked"
    invalid_screenshot_path.mkdir()
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        screenshot_save_path=invalid_screenshot_path,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert state.latest_screenshot is not None
    assert state.latest_screenshot_path is None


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
    assert messages[-1] == "已取消截图选区。"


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
    assert statuses[-1] == "还没有可贴图的截图，请先按 F1 截图。"
    assert messages[-1] == "还没有可贴图的截图，请先按 F1 截图。"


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
    assert statuses[-1] == "已贴出截图：200 x 100 px。"
    assert messages[-1] == "已贴出截图：200 x 100 px。"


def test_pin_hotkey_notifies_state_changed_after_successful_pin():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=200, height=100),
        width=200,
        height=100,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    notifications: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        state_changed_sink=lambda: notifications.append("changed"),
    )

    controller.handle_hotkey_action(HotkeyAction.PIN)

    assert notifications == ["changed"]


def test_translate_hotkey_without_screenshot_prompts_for_capture_first():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == []
    assert statuses[-1] == "还没有可翻译的截图，请先按 F1 截图。"
    assert messages[-1] == "还没有可翻译的截图，请先按 F1 截图。"


def test_translate_hotkey_starts_background_task_then_pins_result():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    translation_renderer = FakeTranslationRenderer()
    translation_task_runner = QueuedTranslationTaskRunner()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        pin_manager=pin_manager,
        translation_client=translation_client,
        translation_renderer=translation_renderer,
        translation_task_runner=translation_task_runner,
        target_language="zh-CN",
        client_version="0.1.0",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == []
    assert translation_renderer.calls == []
    assert pin_manager.pinned_screenshots == []
    assert len(translation_task_runner.jobs) == 1
    assert statuses[-1] == "正在翻译..."
    assert messages[-1] == "正在翻译..."

    translation_task_runner.complete_next()

    assert translation_client.calls == [(screenshot, "zh-CN", "0.1.0")]
    assert translation_renderer.calls[0][0] is screenshot
    assert translation_renderer.calls[0][1].request_id == "mock_123"
    assert pin_manager.pinned_screenshots == [translation_renderer.rendered_screenshot]
    assert pin_manager.pinned_alternates == [screenshot]
    assert state.latest_translated_screenshot is translation_renderer.rendered_screenshot
    assert state.latest_translation_request_id == "mock_123"
    assert statuses[-1] == "已贴出翻译截图：120 x 80 px。"
    assert messages[-4:] == [
        "翻译结果：mock_123，120 x 80 px，1 个文本块。",
        "文本块 block-1：bbox=[10, 20, 80, 24]，译文=Mock translated text",
        "已贴出翻译截图：120 x 80 px。",
        "翻译请求完成。",
    ]


def test_translate_hotkey_notifies_state_changed_after_rendering_result():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    notifications: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        state_changed_sink=lambda: notifications.append("changed"),
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert notifications == ["changed"]


def test_translate_hotkey_uses_updated_target_language():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        target_language="zh-CN",
    )

    controller.set_target_language("ja")
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == [(screenshot, "ja", "0.1.0")]
    assert messages[-1] == "翻译请求完成。"


def test_translation_result_sink_receives_request_id():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    observed_request_ids: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        translation_result_sink=lambda result: observed_request_ids.append(
            result.request_id
        ),
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert observed_request_ids == ["mock_123"]


def test_translate_hotkey_rejects_duplicate_request_while_running():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    translation_task_runner = QueuedTranslationTaskRunner()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        translation_task_runner=translation_task_runner,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert len(translation_task_runner.jobs) == 1
    assert statuses[-1] == "翻译正在进行中。"
    assert messages[-1] == "翻译正在进行中。"


def test_translate_hotkey_logs_background_task_failure():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    translation_task_runner = QueuedTranslationTaskRunner()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        translation_task_runner=translation_task_runner,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    translation_task_runner.fail_next(
        RuntimeError(
            "无法连接翻译后端 http://127.0.0.1:8000。请先启动后端再重试。"
        )
    )

    assert state.latest_translation_request_id is None
    assert state.latest_translated_screenshot is None
    assert statuses[-1] == "翻译请求失败。"
    assert messages[-1] == (
        "翻译请求失败：无法连接翻译后端 "
        "http://127.0.0.1:8000。请先启动后端再重试。"
    )
