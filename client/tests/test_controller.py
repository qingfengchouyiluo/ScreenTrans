from __future__ import annotations

from collections.abc import Callable
from io import BytesIO

from PIL import Image

from client.app.controller import ClientController
from client.app.hotkeys import HotkeyAction
from client.app.screenshot.annotation import ScreenshotAnnotation
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.screenshot.selection import ScreenshotSelection
from client.app.state import ClientState
from client.app.translation.client import (
    TranslationBlock,
    TranslationDiagnostics,
    TranslationResult,
)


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
        self.windows: list[object] = []

    def pin(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.pinned_screenshots.append(screenshot)
        self.pinned_alternates.append(alternate_screenshot)
        self.windows = [FakePinnedWindow(screenshot)]


class FakePinnedWindow:
    def __init__(
        self,
        current_screenshot: CapturedScreenshot,
        translation_source_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.current_screenshot = current_screenshot
        if translation_source_screenshot is not None:
            self.translation_source_screenshot = translation_source_screenshot


class FakeClipboard:
    def __init__(self) -> None:
        self.copied_screenshots: list[CapturedScreenshot] = []
        self.error: Exception | None = None

    def copy(self, screenshot: CapturedScreenshot) -> None:
        if self.error is not None:
            raise self.error
        self.copied_screenshots.append(screenshot)


class FakeScreenshotSaver:
    def __init__(self) -> None:
        self.saved_screenshots: list[CapturedScreenshot] = []
        self.error: Exception | None = None
        self.return_value = True

    def save(self, screenshot: CapturedScreenshot) -> bool:
        if self.error is not None:
            raise self.error
        if self.return_value:
            self.saved_screenshots.append(screenshot)
        return self.return_value


class FakeImageCapture:
    def __init__(self) -> None:
        self.captured_region = None
        image = Image.new("RGB", (80, 60), color=(255, 255, 255))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        self.png_bytes = buffer.getvalue()

    def capture(self, region: ScreenRegion) -> CapturedScreenshot:
        self.captured_region = region
        return CapturedScreenshot(
            region=region,
            width=80,
            height=60,
            png_bytes=self.png_bytes,
        )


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
        self.translation_modes: list[str] = []

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
    ) -> TranslationResult:
        self.calls.append((screenshot, target_language, client_version))
        self.translation_modes.append(translation_mode)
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


class DiagnosticTranslationClient(FakeTranslationClient):
    def __init__(
        self,
        blocks: list[TranslationBlock] | None = None,
        diagnostics: TranslationDiagnostics | None = None,
    ) -> None:
        super().__init__()
        self._blocks = blocks
        self._diagnostics = diagnostics

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
    ) -> TranslationResult:
        self.calls.append((screenshot, target_language, client_version))
        self.translation_modes.append(translation_mode)
        return TranslationResult(
            request_id="openai_compatible_123",
            source_language="auto",
            target_language=target_language,
            image_width=screenshot.width,
            image_height=screenshot.height,
            blocks=self._blocks if self._blocks is not None else [],
            diagnostics=self._diagnostics,
        )


class SequenceTranslationClient(FakeTranslationClient):
    def __init__(self, outcomes: list[TranslationResult | Exception]) -> None:
        super().__init__()
        self._outcomes = outcomes

    def translate_image(
        self,
        screenshot: CapturedScreenshot,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
    ) -> TranslationResult:
        self.calls.append((screenshot, target_language, client_version))
        self.translation_modes.append(translation_mode)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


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

    def cancel_current(self) -> bool:
        if not self.jobs:
            return False

        self.jobs.pop()
        return True


class LateResultTranslationTaskRunner:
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

    def cancel_current(self) -> bool:
        return False


def create_controller(
    state: ClientState,
    messages: list[str],
    statuses: list[str] | None = None,
    session: FakeSelectionSession | None = None,
    capture: FakeCapture | None = None,
    pin_manager: FakePinManager | None = None,
    translation_client: FakeTranslationClient | None = None,
    translation_renderer: FakeTranslationRenderer | None = None,
    translation_task_runner: QueuedTranslationTaskRunner
    | ImmediateTranslationTaskRunner
    | None = None,
    target_language: str = "zh-CN",
    translation_mode: str = "vision",
    translation_speed: str = "balanced",
    client_version: str = "0.2.0-rc1",
    translation_result_sink: Callable[[TranslationResult], None] | None = None,
    state_changed_sink: Callable[[], None] | None = None,
    translation_activity_sink: Callable[[bool], None] | None = None,
    clipboard: FakeClipboard | None = None,
    screenshot_saver: FakeScreenshotSaver | None = None,
) -> ClientController:
    return ClientController(
        state=state,
        message_sink=messages.append,
        status_sink=(statuses if statuses is not None else []).append,
        selection_factory=lambda: session or FakeSelectionSession(),
        screen_capture=capture or FakeCapture(),
        pin_manager=pin_manager or FakePinManager(),
        translation_client=translation_client or FakeTranslationClient(),
        translation_renderer=translation_renderer or FakeTranslationRenderer(),
        translation_task_runner=translation_task_runner
        or ImmediateTranslationTaskRunner(),
        target_language=target_language,
        translation_mode=translation_mode,
        translation_speed=translation_speed,
        client_version=client_version,
        translation_result_sink=translation_result_sink,
        state_changed_sink=state_changed_sink,
        translation_activity_sink=translation_activity_sink,
        clipboard=clipboard or FakeClipboard(),
        screenshot_saver=screenshot_saver or FakeScreenshotSaver(),
    )


def test_capture_hotkey_starts_selection_and_stores_screenshot():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    session = FakeSelectionSession()
    capture = FakeCapture()
    pin_manager = FakePinManager()
    clipboard = FakeClipboard()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        session=session,
        capture=capture,
        pin_manager=pin_manager,
        clipboard=clipboard,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert session.started is True
    assert capture.captured_region == ScreenRegion(x=10, y=20, width=300, height=120)
    assert state.latest_screenshot is not None
    assert state.latest_screenshot.width == 300
    assert state.latest_screenshot.height == 120
    assert state.latest_screenshot_path is None
    assert clipboard.copied_screenshots == [state.latest_screenshot]
    assert pin_manager.pinned_screenshots == []
    assert statuses[-1] == "截图完成：300 x 120 px，不包含标注。"
    assert messages[-1] == (
        "已复制截图到剪贴板：300 x 120 px，不包含标注。"
        "按 F2 贴图，或按 F3 翻译。"
    )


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


def test_capture_hotkey_keeps_screenshot_when_clipboard_copy_fails():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    clipboard = FakeClipboard()
    clipboard.error = RuntimeError("clipboard unavailable")
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        clipboard=clipboard,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(ScreenRegion(x=10, y=20, width=300, height=120))

    assert state.latest_screenshot is not None
    assert state.latest_screenshot_path is None
    assert clipboard.copied_screenshots == []
    assert messages[-1] == "复制截图到剪贴板失败：clipboard unavailable"


def test_capture_hotkey_applies_selection_annotations_before_clipboard_copy():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    capture = FakeImageCapture()
    clipboard = FakeClipboard()
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        capture=capture,
        clipboard=clipboard,
    )

    selection = ScreenshotSelection(
        region=ScreenRegion(x=10, y=20, width=80, height=60),
        annotations=(
            ScreenshotAnnotation(
                kind="rectangle",
                points=((10, 10), (50, 40)),
                color=(245, 72, 72),
            ),
        ),
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(selection)

    assert capture.captured_region == ScreenRegion(x=10, y=20, width=80, height=60)
    assert state.latest_screenshot is not None
    assert state.latest_screenshot.png_bytes != capture.png_bytes
    assert clipboard.copied_screenshots == [state.latest_screenshot]
    assert "截图完成：80 x 60 px，包含 1 个标注。" in messages
    assert messages[-1] == (
        "已复制截图到剪贴板：80 x 60 px，包含 1 个标注。"
        "按 F2 贴图，或按 F3 翻译。"
    )


def test_capture_hotkey_saves_screenshot_when_selection_requests_save():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    capture = FakeImageCapture()
    screenshot_saver = FakeScreenshotSaver()
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        capture=capture,
        screenshot_saver=screenshot_saver,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(
        ScreenshotSelection(
            region=ScreenRegion(x=10, y=20, width=80, height=60),
            save_requested=True,
        )
    )

    assert state.latest_screenshot is not None
    assert screenshot_saver.saved_screenshots == [state.latest_screenshot]
    assert messages[-1] == "已保存截图：80 x 60 px。"


def test_capture_hotkey_logs_cancelled_save_when_save_dialog_is_cancelled():
    state = ClientState()
    messages: list[str] = []
    session = FakeSelectionSession()
    capture = FakeImageCapture()
    screenshot_saver = FakeScreenshotSaver()
    screenshot_saver.return_value = False
    controller = create_controller(
        state=state,
        messages=messages,
        session=session,
        capture=capture,
        screenshot_saver=screenshot_saver,
    )

    controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    session.on_selected(
        ScreenshotSelection(
            region=ScreenRegion(x=10, y=20, width=80, height=60),
            save_requested=True,
        )
    )

    assert state.latest_screenshot is not None
    assert screenshot_saver.saved_screenshots == []
    assert messages[-1] == "已取消保存截图。"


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
    assert statuses[-1] == (
        "已贴出截图：200 x 100 px。"
        "滚轮可缩放，右键可复制/保存/重置/关闭。"
    )
    assert messages[-1] == (
        "已贴出截图：200 x 100 px。"
        "滚轮可缩放，右键可复制/保存/重置/关闭。"
    )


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
        client_version="0.2.0-rc1",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == []
    assert translation_renderer.calls == []
    assert pin_manager.pinned_screenshots == []
    assert len(translation_task_runner.jobs) == 1
    assert statuses[-1] == "翻译阶段：视觉模型识别和翻译中。"
    assert messages[-4] == "正在翻译最近截图（原图）：120 x 80 px。"
    assert messages[-3] == (
        "当前翻译模式：视觉模型模式。"
        "本次实际模式：视觉模型模式。"
        "速度策略：平衡。"
        "翻译完成后会显示图片体积、OCR 耗时、模型翻译耗时和总耗时。"
    )
    assert messages[-2] == "翻译阶段：准备图片和上传请求。"
    assert messages[-1] == "翻译阶段：视觉模型识别和翻译中。"

    translation_task_runner.complete_next()

    assert translation_client.calls == [(screenshot, "zh-CN", "0.2.0-rc1")]
    assert translation_client.translation_modes == ["vision"]
    assert translation_renderer.calls[0][0] is screenshot
    assert translation_renderer.calls[0][1].request_id == "mock_123"
    assert pin_manager.pinned_screenshots == [translation_renderer.rendered_screenshot]
    assert pin_manager.pinned_alternates == [screenshot]
    assert state.latest_translated_screenshot is translation_renderer.rendered_screenshot
    assert state.latest_translation_request_id == "mock_123"
    assert statuses[-1] == (
        "翻译完成：已更新当前贴图为译图，120 x 80 px。"
        "单击贴图可切换原图/译图。"
    )
    assert messages[-5:] == [
        "翻译结果：mock_123，120 x 80 px，1 个文本块。",
        "文本块 block-1：bbox=[10, 20, 80, 24]，译文=Mock translated text",
        "翻译阶段：渲染覆盖图中。",
        (
            "翻译完成：已更新当前贴图为译图，120 x 80 px。"
            "单击贴图可切换原图/译图。"
        ),
        "翻译请求完成：已更新贴图。",
    ]


def test_translate_hotkey_logs_current_pin_as_translation_source():
    latest_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"latest-png",
    )
    pinned_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=9, y=10, width=220, height=160),
        width=220,
        height=160,
        png_bytes=b"pinned-png",
    )
    state = ClientState(latest_screenshot=latest_screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    pin_manager = FakePinManager()
    pin_manager.windows = [FakePinnedWindow(pinned_screenshot)]
    translation_client = FakeTranslationClient()
    translation_task_runner = QueuedTranslationTaskRunner()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        pin_manager=pin_manager,
        translation_client=translation_client,
        translation_task_runner=translation_task_runner,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    translation_task_runner.complete_next()

    assert translation_client.calls == [(pinned_screenshot, "zh-CN", "0.2.0-rc1")]
    assert translation_client.translation_modes == ["vision"]
    assert "正在翻译当前贴图：220 x 160 px。" in messages


def test_translate_hotkey_uses_original_source_when_pin_shows_translated_image():
    latest_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"latest-png",
    )
    original_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=9, y=10, width=220, height=160),
        width=220,
        height=160,
        png_bytes=b"original-png",
    )
    translated_screenshot = CapturedScreenshot(
        region=ScreenRegion(x=9, y=10, width=220, height=160),
        width=220,
        height=160,
        png_bytes=b"translated-png",
    )
    state = ClientState(latest_screenshot=latest_screenshot)
    messages: list[str] = []
    pin_manager = FakePinManager()
    pin_manager.windows = [
        FakePinnedWindow(
            translated_screenshot,
            translation_source_screenshot=original_screenshot,
        )
    ]
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        pin_manager=pin_manager,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == [(original_screenshot, "zh-CN", "0.2.0-rc1")]
    assert "正在翻译当前贴图：220 x 160 px。" in messages


def test_translate_hotkey_logs_provider_diagnostics_after_success():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    diagnostics = TranslationDiagnostics(
        provider="openai_compatible",
        model="local-vision-model",
        real_api=True,
        image_width=120,
        image_height=80,
        block_count=1,
        parser_fallback_used=True,
        parser_mode="markdown_fence",
        error_type=None,
        retry_count=1,
        retry_succeeded=True,
        zero_blocks=False,
    )
    translation_client = DiagnosticTranslationClient(
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 20, 80, 24],
                source_text="Hello",
                translated_text="你好",
                confidence=0.99,
            )
        ],
        diagnostics=diagnostics,
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert (
        "翻译诊断：provider=openai_compatible，模型类型=视觉模型，模型=local-vision-model，"
        "真实 API=是，模式=视觉模型模式，文本块=1，解析=markdown_fence（容错），"
        "重试=1 次，最终成功=是。"
    ) in messages


def test_translate_hotkey_logs_guidance_when_no_text_blocks_returned():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    diagnostics = TranslationDiagnostics(
        provider="openai_compatible",
        model="local-vision-model",
        real_api=True,
        image_width=120,
        image_height=80,
        block_count=0,
        parser_fallback_used=False,
        parser_mode="strict_json",
        error_type=None,
        retry_count=0,
        retry_succeeded=False,
        zero_blocks=True,
    )
    translation_client = DiagnosticTranslationClient(
        blocks=[],
        diagnostics=diagnostics,
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert (
        "未识别到文本块：可能是截图区域没有文字、模型不支持图片理解，"
        "或模型返回格式异常。可以尝试重新框选更小、更清晰的文字区域，"
        "或更换支持视觉理解的模型。"
    ) in messages


def test_translate_hotkey_reuses_session_cache_for_same_screenshot():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    translation_renderer = FakeTranslationRenderer()
    controller = create_controller(
        state=state,
        messages=messages,
        pin_manager=pin_manager,
        translation_client=translation_client,
        translation_renderer=translation_renderer,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert controller.translation_cache_entry_count == 1
    assert len(translation_client.calls) == 1
    assert translation_client.translation_modes == ["vision"]
    assert len(translation_renderer.calls) == 2
    assert any("已命中会话翻译缓存" in message for message in messages)
    assert any("本次不会重复请求模型" in message for message in messages)


def test_clear_translation_cache_returns_count_and_logs_empty_state():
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

    assert controller.translation_cache_entry_count == 1
    assert controller.clear_translation_cache("测试清理") == 1
    assert controller.translation_cache_entry_count == 0
    assert notifications[-1] == "changed"
    assert "已清理会话翻译缓存 1 条：测试清理。" in messages

    assert controller.clear_translation_cache(log_when_empty=True) == 0
    assert messages[-1] == "会话翻译缓存已经为空。"


def test_translate_hotkey_cache_is_separated_by_target_language():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        pin_manager=pin_manager,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.set_target_language("ja")
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == [
        (screenshot, "zh-CN", "0.2.0-rc1"),
        (screenshot, "ja", "0.2.0-rc1"),
    ]


def test_translation_cache_is_cleared_when_translation_mode_changes():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        pin_manager=pin_manager,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    controller.set_translation_mode("ocr_text")
    controller.set_translation_mode("vision")
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert len(translation_client.calls) == 2
    assert any("已清理会话翻译缓存 1 条：翻译模式已变化。" in message for message in messages)


def test_translation_cache_is_cleared_when_target_language_changes():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    controller.set_target_language("ja")

    assert controller.translation_cache_entry_count == 0
    assert any("已清理会话翻译缓存 1 条：目标语言已变化。" in message for message in messages)


def test_translation_cache_is_cleared_when_translation_speed_changes():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=360, height=240),
        width=360,
        height=240,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        pin_manager=pin_manager,
        translation_client=translation_client,
        translation_mode="auto",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    controller.set_translation_speed("quality")
    pin_manager.windows = [FakePinnedWindow(screenshot)]
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert len(translation_client.calls) == 2
    assert any("已清理会话翻译缓存 1 条：速度策略已变化。" in message for message in messages)


def test_translate_hotkey_logs_timing_and_slow_guidance_after_success():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=3200, height=1800),
        width=3200,
        height=1800,
        png_bytes=b"png",
    )
    diagnostics = TranslationDiagnostics(
        provider="openai_compatible",
        model="local-vision-model",
        real_api=True,
        image_width=3200,
        image_height=1800,
        block_count=1,
        parser_fallback_used=False,
        parser_mode="strict_json",
        error_type=None,
        retry_count=1,
        retry_succeeded=True,
        zero_blocks=False,
        original_image_width=3200,
        original_image_height=1800,
        upload_image_width=1600,
        upload_image_height=900,
        original_image_bytes=2_097_152,
        upload_image_bytes=524_288,
        image_optimized=True,
        client_prepare_ms=120,
        client_http_ms=18_500,
        client_total_ms=18_700,
        backend_total_ms=18_000,
        model_call_ms=17_500,
        parse_ms=30,
        retry_model_call_ms=8_000,
    )
    translation_client = DiagnosticTranslationClient(diagnostics=diagnostics)
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert any("图片：原图=3200 x 1800" in message for message in messages)
    assert any("耗时：总耗时=18.7 s" in message for message in messages)
    assert any("本次翻译耗时较长" in message for message in messages)


def test_translate_hotkey_logs_ocr_slow_guidance_after_success():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=1200, height=900),
        width=1200,
        height=900,
        png_bytes=b"png",
    )
    diagnostics = TranslationDiagnostics(
        provider="openai_compatible",
        model="fast-text-model",
        real_api=True,
        image_width=1200,
        image_height=900,
        block_count=1,
        parser_fallback_used=False,
        parser_mode="strict_json",
        translation_mode="ocr_text",
        error_type=None,
        retry_count=0,
        retry_succeeded=False,
        zero_blocks=False,
        client_total_ms=22_400,
        backend_total_ms=21_900,
        ocr_ms=9_600,
        text_translation_ms=12_100,
        ocr_raw_block_count=12,
        ocr_merged_block_count=5,
        ocr_prompt_block_count=4,
    )
    translation_client = DiagnosticTranslationClient(
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 20, 80, 24],
                source_text="Hello",
                translated_text="你好",
                confidence=0.99,
            )
        ],
        diagnostics=diagnostics,
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="ocr_text",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert any("耗时：总耗时=22.4 s" in message for message in messages)
    assert any(
        "OCR文本块：原始=12，合并=5，发送文本模型=4。" in message
        for message in messages
    )
    assert any(
        "OCR 快速模式耗时较长：22.4 s。OCR=9.6 s，文本翻译=12.1 s。"
        in message
        for message in messages
    )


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

    assert translation_client.calls == [(screenshot, "ja", "0.2.0-rc1")]
    assert messages[-1] == "翻译请求完成：已更新贴图。"


def test_translate_hotkey_uses_updated_translation_mode():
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
        translation_mode="vision",
    )

    controller.set_translation_mode("ocr_text")
    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.calls == [(screenshot, "zh-CN", "0.2.0-rc1")]
    assert translation_client.translation_modes == ["ocr_text"]
    assert any("当前翻译模式：OCR 快速模式。" in message for message in messages)
    assert any(
        message == "翻译阶段：OCR 识别中，随后进入文本模型翻译中。"
        for message in messages
    )


def test_translate_hotkey_auto_mode_uses_vision_for_small_screenshot():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=360, height=240),
        width=360,
        height=240,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.translation_modes == ["vision"]
    assert any(
        "当前翻译模式：自动选择模式。本次实际模式：视觉模型模式。"
        in message
        for message in messages
    )


def test_translate_hotkey_auto_mode_uses_ocr_for_large_screenshot():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=1200, height=800),
        width=1200,
        height=800,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.translation_modes == ["ocr_text"]
    assert any(
        "当前翻译模式：自动选择模式。本次实际模式：OCR 快速模式。"
        in message
        for message in messages
    )
    assert "翻译阶段：OCR 识别中，随后进入文本模型翻译中。" in messages


def test_translate_hotkey_auto_fast_speed_uses_ocr_for_medium_screenshot():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=640, height=360),
        width=640,
        height=360,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
        translation_speed="fast",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert controller.translation_speed == "fast"
    assert translation_client.translation_modes == ["ocr_text"]
    assert any("速度策略：速度优先。" in message for message in messages)


def test_translate_hotkey_auto_quality_speed_keeps_medium_screenshot_on_vision():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=1200, height=700),
        width=1200,
        height=700,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = FakeTranslationClient()
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
        translation_speed="quality",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert controller.translation_speed == "quality"
    assert translation_client.translation_modes == ["vision"]
    assert any("速度策略：质量优先。" in message for message in messages)


def test_translate_hotkey_auto_mode_falls_back_to_vision_for_empty_ocr_result():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=1200, height=800),
        width=1200,
        height=800,
        png_bytes=b"png",
    )
    ocr_result = TranslationResult(
        request_id="ocr_empty",
        source_language="auto",
        target_language="zh-CN",
        image_width=1200,
        image_height=800,
        blocks=[],
        diagnostics=TranslationDiagnostics(
            provider="openai_compatible",
            model="local-text-model",
            real_api=True,
            image_width=1200,
            image_height=800,
            block_count=0,
            parser_fallback_used=False,
            parser_mode="ocr_no_text",
            translation_mode="ocr_text",
            zero_blocks=True,
        ),
    )
    vision_result = TranslationResult(
        request_id="vision_success",
        source_language="auto",
        target_language="zh-CN",
        image_width=1200,
        image_height=800,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 20, 80, 24],
                source_text="Hello",
                translated_text="你好",
                confidence=0.99,
            )
        ],
        diagnostics=TranslationDiagnostics(
            provider="openai_compatible",
            model="local-vision-model",
            real_api=True,
            image_width=1200,
            image_height=800,
            block_count=1,
            parser_fallback_used=False,
            parser_mode="strict_json",
            translation_mode="vision",
            zero_blocks=False,
        ),
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = SequenceTranslationClient([ocr_result, vision_result])
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.translation_modes == ["ocr_text", "vision"]
    assert state.latest_translation_request_id == "vision_success"
    assert (
        "自动模式兜底：OCR 快速模式未得到可用结果，已改用视觉模型完成。"
        in messages
    )


def test_translate_hotkey_auto_fast_speed_does_not_fallback_for_empty_ocr_result():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=640, height=360),
        width=640,
        height=360,
        png_bytes=b"png",
    )
    ocr_result = TranslationResult(
        request_id="ocr_empty",
        source_language="auto",
        target_language="zh-CN",
        image_width=640,
        image_height=360,
        blocks=[],
        diagnostics=TranslationDiagnostics(
            provider="openai_compatible",
            model="local-text-model",
            real_api=True,
            image_width=640,
            image_height=360,
            block_count=0,
            parser_fallback_used=False,
            parser_mode="ocr_no_text",
            translation_mode="ocr_text",
            zero_blocks=True,
        ),
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = SequenceTranslationClient([ocr_result])
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
        translation_speed="fast",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.translation_modes == ["ocr_text"]
    assert state.latest_translation_request_id == "ocr_empty"
    assert not any("自动模式兜底" in message for message in messages)


def test_translate_hotkey_auto_mode_falls_back_to_vision_when_ocr_unavailable():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=1200, height=800),
        width=1200,
        height=800,
        png_bytes=b"png",
    )
    vision_result = TranslationResult(
        request_id="vision_success",
        source_language="auto",
        target_language="zh-CN",
        image_width=1200,
        image_height=800,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 20, 80, 24],
                source_text="Hello",
                translated_text="你好",
                confidence=0.99,
            )
        ],
        diagnostics=TranslationDiagnostics(
            provider="openai_compatible",
            model="local-vision-model",
            real_api=True,
            image_width=1200,
            image_height=800,
            block_count=1,
            parser_fallback_used=False,
            parser_mode="strict_json",
            translation_mode="vision",
            zero_blocks=False,
        ),
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    translation_client = SequenceTranslationClient(
        [
            RuntimeError("OCR 快速模式不可用：当前后端缺少 Windows OCR 运行库。"),
            vision_result,
        ]
    )
    controller = create_controller(
        state=state,
        messages=messages,
        translation_client=translation_client,
        translation_mode="auto",
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)

    assert translation_client.translation_modes == ["ocr_text", "vision"]
    assert state.latest_translation_request_id == "vision_success"
    assert (
        "自动模式兜底：OCR 快速模式未得到可用结果，已改用视觉模型完成。"
        in messages
    )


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


def test_cancel_translation_without_running_task_logs_clear_message():
    state = ClientState()
    messages: list[str] = []
    statuses: list[str] = []
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
    )

    controller.cancel_translation()

    assert statuses[-1] == "当前没有正在进行的翻译。"
    assert messages[-1] == "当前没有正在进行的翻译。"


def test_cancel_translation_ignores_late_background_result():
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=1, y=2, width=120, height=80),
        width=120,
        height=80,
        png_bytes=b"png",
    )
    state = ClientState(latest_screenshot=screenshot)
    messages: list[str] = []
    statuses: list[str] = []
    activities: list[bool] = []
    observed_results: list[str] = []
    pin_manager = FakePinManager()
    translation_client = FakeTranslationClient()
    translation_renderer = FakeTranslationRenderer()
    translation_task_runner = LateResultTranslationTaskRunner()
    controller = create_controller(
        state=state,
        messages=messages,
        statuses=statuses,
        pin_manager=pin_manager,
        translation_client=translation_client,
        translation_renderer=translation_renderer,
        translation_task_runner=translation_task_runner,
        translation_result_sink=lambda result: observed_results.append(
            result.request_id
        ),
        translation_activity_sink=activities.append,
    )

    controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    controller.cancel_translation()
    translation_task_runner.complete_next()

    assert activities == [True, False]
    assert statuses[-1] == "已取消当前翻译。"
    assert messages[-1] == (
        "已取消当前翻译；后台请求如果稍后返回，将不会更新贴图或历史记录。"
    )
    assert translation_client.calls == [(screenshot, "zh-CN", "0.2.0-rc1")]
    assert translation_renderer.calls == []
    assert pin_manager.pinned_screenshots == []
    assert observed_results == []
    assert state.latest_translation_request_id is None
    assert state.latest_translated_screenshot is None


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
