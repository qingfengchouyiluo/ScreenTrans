from __future__ import annotations

import hashlib
import logging
from collections import OrderedDict
from collections.abc import Callable
from typing import Protocol

from client.app.hotkeys import HotkeyAction, describe_hotkey_action
from client.app.screenshot.annotation import render_annotations
from client.app.screenshot.capture import CapturedScreenshot, ScreenCapture, ScreenRegion
from client.app.screenshot.selection import ScreenshotSelection
from client.app.state import ClientState
from client.app.translation.client import (
    ScreenshotTranslationClient,
    TranslationDiagnostics,
    TranslationResult,
)
from client.app.translation.renderer import TranslationRenderer
from client.app.translation.worker import TranslationTaskRunner


logger = logging.getLogger(__name__)
_SLOW_TRANSLATION_MS = 15_000
_AUTO_OCR_AREA_THRESHOLD = 450_000
_AUTO_OCR_WIDTH_THRESHOLD = 900
_AUTO_OCR_HEIGHT_THRESHOLD = 520
_FAST_AUTO_OCR_AREA_THRESHOLD = 120_000
_FAST_AUTO_OCR_WIDTH_THRESHOLD = 520
_FAST_AUTO_OCR_HEIGHT_THRESHOLD = 320
_QUALITY_AUTO_OCR_AREA_THRESHOLD = 900_000
_QUALITY_AUTO_OCR_WIDTH_THRESHOLD = 1400
_QUALITY_AUTO_OCR_HEIGHT_THRESHOLD = 900
_TRANSLATION_SPEEDS = {"balanced", "fast", "quality"}
_TRANSLATION_CACHE_LIMIT = 20


class ManualSelectionSession(Protocol):
    def start(
        self,
        on_selected: Callable[[ScreenRegion | ScreenshotSelection], None],
        on_cancelled: Callable[[], None],
    ) -> None: ...


class ScreenshotPinManager(Protocol):
    @property
    def windows(self) -> list[object]: ...

    def pin(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> object: ...


class ScreenshotClipboard(Protocol):
    def copy(self, screenshot: CapturedScreenshot) -> None: ...


class ScreenshotSaver(Protocol):
    def save(self, screenshot: CapturedScreenshot) -> bool: ...


class ClientController:
    def __init__(
        self,
        state: ClientState,
        message_sink: Callable[[str], None],
        status_sink: Callable[[str], None],
        selection_factory: Callable[[], ManualSelectionSession],
        screen_capture: ScreenCapture,
        pin_manager: ScreenshotPinManager,
        clipboard: ScreenshotClipboard,
        screenshot_saver: ScreenshotSaver | None,
        translation_client: ScreenshotTranslationClient,
        translation_renderer: TranslationRenderer,
        translation_task_runner: TranslationTaskRunner,
        target_language: str,
        client_version: str,
        translation_mode: str = "vision",
        translation_speed: str = "balanced",
        translation_result_sink: Callable[[TranslationResult], None] | None = None,
        state_changed_sink: Callable[[], None] | None = None,
        translation_activity_sink: Callable[[bool], None] | None = None,
    ) -> None:
        self._state = state
        self._message_sink = message_sink
        self._status_sink = status_sink
        self._selection_factory = selection_factory
        self._screen_capture = screen_capture
        self._pin_manager = pin_manager
        self._clipboard = clipboard
        self._screenshot_saver = screenshot_saver
        self._translation_client = translation_client
        self._translation_renderer = translation_renderer
        self._translation_task_runner = translation_task_runner
        self._target_language = target_language
        self._translation_mode = translation_mode
        self._translation_speed = self._normalize_translation_speed(translation_speed)
        self._client_version = client_version
        self._translation_result_sink = translation_result_sink
        self._state_changed_sink = state_changed_sink
        self._translation_activity_sink = translation_activity_sink
        self._active_selection: ManualSelectionSession | None = None
        self._translation_in_progress = False
        self._next_translation_token = 1
        self._active_translation_token: int | None = None
        self._active_translation_mode: str | None = None
        self._translation_cache: OrderedDict[
            tuple[str, int, int, str, str],
            TranslationResult,
        ] = OrderedDict()

    @property
    def translation_in_progress(self) -> bool:
        return self._translation_in_progress

    @property
    def translation_mode(self) -> str:
        return self._translation_mode

    @property
    def translation_speed(self) -> str:
        return self._translation_speed

    @property
    def translation_cache_entry_count(self) -> int:
        return len(self._translation_cache)

    @property
    def active_translation_mode(self) -> str:
        return self._active_translation_mode or self._translation_mode

    def set_target_language(self, target_language: str) -> None:
        if target_language != self._target_language:
            self.clear_translation_cache("目标语言已变化")
        self._target_language = target_language
        self._log(f"目标语言已切换为 {target_language}。")

    def set_translation_mode(self, translation_mode: str) -> None:
        self._translation_mode = translation_mode
        self.clear_translation_cache("翻译模式已变化")
        self._log(f"翻译模式已切换为 {self._format_current_translation_mode_label()}。")

    def set_translation_speed(self, translation_speed: str) -> None:
        self._translation_speed = self._normalize_translation_speed(translation_speed)
        self.clear_translation_cache("速度策略已变化")
        self._log(f"速度策略已切换为 {self._format_translation_speed_label()}。")

    def clear_translation_cache(
        self,
        reason: str = "",
        *,
        log_when_empty: bool = False,
    ) -> int:
        if not self._translation_cache:
            if log_when_empty:
                self._log("会话翻译缓存已经为空。")
            return 0

        cleared_count = len(self._translation_cache)
        self._translation_cache.clear()
        reason_suffix = f"：{reason}" if reason else ""
        self._log(f"已清理会话翻译缓存 {cleared_count} 条{reason_suffix}。")
        self._notify_state_changed()
        return cleared_count

    def handle_hotkey_action(self, action: HotkeyAction) -> None:
        message = describe_hotkey_action(action)
        self._set_status(message)
        self._log(message)

        if action is HotkeyAction.CAPTURE:
            self._start_capture_selection()
        elif action is HotkeyAction.PIN:
            self._pin_latest_screenshot()
        elif action is HotkeyAction.TRANSLATE:
            self._translate_latest_screenshot()

    def cancel_translation(self) -> None:
        if not self._translation_in_progress:
            message = "当前没有正在进行的翻译。"
            self._set_status(message)
            self._log(message)
            return

        self._translation_in_progress = False
        self._active_translation_token = None
        self._active_translation_mode = None
        self._cancel_running_translation_task()
        self._notify_translation_activity(False)
        self._set_status("已取消当前翻译。")
        self._log("已取消当前翻译；后台请求如果稍后返回，将不会更新贴图或历史记录。")

    def _start_capture_selection(self) -> None:
        if self._active_selection is not None:
            self._log("截图选区已经打开。")
            return

        self._log("请拖动鼠标选择截图区域，按 Esc 取消。")
        session = self._selection_factory()
        self._active_selection = session
        session.start(self._capture_selected_region, self._cancel_capture_selection)

    def _capture_selected_region(
        self,
        selection: ScreenRegion | ScreenshotSelection,
    ) -> None:
        region = self._selection_region(selection)
        try:
            screenshot = self._screen_capture.capture(region)
        except Exception as exc:
            logger.exception("Screenshot capture failed")
            self._clear_active_selection()
            self._set_status("截图失败。")
            self._log(f"截图失败：{exc}")
            return

        annotations = self._selection_annotations(selection)
        annotation_count = len(annotations)
        if annotations:
            try:
                screenshot = render_annotations(screenshot, annotations)
            except Exception as exc:
                logger.exception("Screenshot annotation rendering failed")
                self._clear_active_selection()
                self._set_status("截图标注渲染失败。")
                self._log(f"截图标注渲染失败：{exc}")
                return

        self._state.latest_screenshot = screenshot
        self._state.latest_screenshot_path = None
        self._clear_active_selection()
        message = self._format_captured_message(screenshot, annotation_count)
        self._set_status(message)
        self._log(message)
        self._copy_capture_to_clipboard(screenshot, annotation_count)
        self._save_capture_if_requested(screenshot, selection)
        self._notify_state_changed()

    def _cancel_capture_selection(self) -> None:
        self._clear_active_selection()
        self._set_status("已取消截图选区。")
        self._log("已取消截图选区。")

    def _pin_latest_screenshot(self) -> None:
        screenshot = self._state.latest_screenshot
        if screenshot is None:
            message = "还没有可贴图的截图，请先按 F1 截图。"
            self._set_status(message)
            self._log(message)
            return

        try:
            self._pin_manager.pin(screenshot)
        except Exception as exc:
            logger.exception("Pin window creation failed")
            self._set_status("创建贴图窗口失败。")
            self._log(f"创建贴图窗口失败：{exc}")
            return

        message = self._format_pin_message(screenshot)
        self._set_status(message)
        self._log(message)
        self._notify_state_changed()

    def _copy_capture_to_clipboard(
        self,
        screenshot: CapturedScreenshot,
        annotation_count: int,
    ) -> None:
        try:
            self._clipboard.copy(screenshot)
        except Exception as exc:
            logger.exception("Screenshot clipboard copy failed")
            self._log(f"复制截图到剪贴板失败：{exc}")
            return

        self._log(
            f"已复制截图到剪贴板：{screenshot.width} x {screenshot.height} px，"
            f"{self._format_annotation_summary(annotation_count)}。"
            "按 F2 贴图，或按 F3 翻译。"
        )

    def _save_capture_if_requested(
        self,
        screenshot: CapturedScreenshot,
        selection: ScreenRegion | ScreenshotSelection,
    ) -> None:
        if not isinstance(selection, ScreenshotSelection) or not selection.save_requested:
            return

        if self._screenshot_saver is None:
            self._log("保存截图失败：保存功能未初始化。")
            return

        try:
            saved = self._screenshot_saver.save(screenshot)
        except Exception as exc:
            logger.exception("Screenshot save failed")
            self._log(f"保存截图失败：{exc}")
            return

        if saved:
            self._log(f"已保存截图：{screenshot.width} x {screenshot.height} px。")
        else:
            self._log("已取消保存截图。")

    def _translate_latest_screenshot(self) -> None:
        screenshot, source_label = self._translation_source_screenshot()
        if screenshot is None:
            message = "还没有可翻译的截图，请先按 F1 截图。"
            self._set_status(message)
            self._log(message)
            return

        if self._translation_in_progress:
            message = "翻译正在进行中。"
            self._set_status(message)
            self._log(message)
            return

        effective_translation_mode = self._effective_translation_mode_for_screenshot(
            screenshot
        )
        cached_result = self._get_cached_translation(
            screenshot,
            effective_translation_mode,
        )
        if cached_result is not None:
            message = (
                "已命中会话翻译缓存："
                f"{screenshot.width} x {screenshot.height} px，"
                f"模式={self._format_translation_mode_label(effective_translation_mode)}，"
                f"目标语言={self._target_language}。"
                "本次不会重复请求模型。"
            )
            self._set_status(message)
            self._log(message)
            self._record_translation_result(screenshot, cached_result)
            return

        task_token = self._begin_translation_task(effective_translation_mode)
        message = (
            f"正在翻译{source_label}："
            f"{screenshot.width} x {screenshot.height} px。"
        )
        self._set_status(message)
        self._log(message)
        self._log(
            f"当前翻译模式：{self._format_current_translation_mode_label()}。"
            f"本次实际模式：{self._format_translation_mode_label(effective_translation_mode)}。"
            f"速度策略：{self._format_translation_speed_label()}。"
            "翻译完成后会显示图片体积、OCR 耗时、模型翻译耗时和总耗时。"
        )
        self._log("翻译阶段：准备图片和上传请求。")
        mode_stage = self._format_translation_waiting_stage(effective_translation_mode)
        self._set_status(mode_stage)
        self._log(mode_stage)

        def run_translation() -> TranslationResult:
            return self._translate_with_optional_auto_fallback(
                screenshot=screenshot,
                translation_mode=effective_translation_mode,
            )

        try:
            self._translation_task_runner.start(
                run_translation,
                lambda result: self._handle_translation_success(
                    task_token,
                    screenshot,
                    result,
                    effective_translation_mode,
                ),
                lambda exc: self._handle_translation_failure(task_token, exc),
            )
        except Exception as exc:
            self._finish_translation_task(task_token)
            logger.exception("Translation task failed to start")
            self._set_status("启动翻译任务失败。")
            self._log(f"启动翻译任务失败：{exc}")
            return

    def _handle_translation_success(
        self,
        task_token: int,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
        requested_translation_mode: str,
    ) -> None:
        if not self._is_active_translation_task(task_token):
            return

        try:
            self._log_auto_fallback_if_used(requested_translation_mode, result)
            self._store_cached_translation(
                screenshot,
                requested_translation_mode,
                result,
            )
            self._record_translation_result(screenshot, result)
        finally:
            self._finish_translation_task(task_token)

    def _record_translation_result(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> None:
        self._state.latest_translation_request_id = result.request_id
        if self._translation_result_sink is not None:
            self._translation_result_sink(result)

        summary = self._format_translation_summary(result)
        self._set_status(summary)
        self._log(summary)
        if result.diagnostics is not None:
            self._log(self._format_extended_translation_diagnostics(result.diagnostics))
            slow_guidance = self._format_slow_translation_guidance(result.diagnostics)
            if slow_guidance is not None:
                self._log(slow_guidance)
        if not result.blocks:
            self._log(self._format_zero_blocks_guidance(result.diagnostics))
        for block in result.blocks:
            self._log(
                f"文本块 {block.id}：bbox={block.bbox}，"
                f"译文={block.translated_text}"
            )

        try:
            render_stage = "翻译阶段：渲染覆盖图中。"
            self._set_status(render_stage)
            self._log(render_stage)
            translated_screenshot = self._translation_renderer.render(screenshot, result)
            self._pin_manager.pin(
                translated_screenshot,
                alternate_screenshot=screenshot,
            )
        except Exception as exc:
            logger.exception("Translated screenshot rendering failed")
            self._set_status("渲染翻译截图失败。")
            self._log(f"渲染翻译截图失败：{exc}")
            return

        self._state.latest_translated_screenshot = translated_screenshot
        pinned_message = (
            "翻译完成：已更新当前贴图为译图，"
            f"{translated_screenshot.width} x {translated_screenshot.height} px。"
            "单击贴图可切换原图/译图。"
        )
        self._set_status(pinned_message)
        self._log(pinned_message)
        self._log("翻译请求完成：已更新贴图。")
        self._notify_state_changed()

    def _handle_translation_failure(self, task_token: int, exc: Exception) -> None:
        if not self._is_active_translation_task(task_token):
            return

        self._finish_translation_task(task_token)
        logger.error("Translation request failed: %s", exc)
        self._set_status("翻译请求失败。")
        self._log(f"翻译请求失败：{self._format_exception(exc)}")

    def _begin_translation_task(self, effective_translation_mode: str) -> int:
        task_token = self._next_translation_token
        self._next_translation_token += 1
        self._translation_in_progress = True
        self._active_translation_token = task_token
        self._active_translation_mode = effective_translation_mode
        self._notify_translation_activity(True)
        return task_token

    def _finish_translation_task(self, task_token: int) -> None:
        if not self._is_active_translation_task(task_token):
            return

        self._translation_in_progress = False
        self._active_translation_token = None
        self._active_translation_mode = None
        self._notify_translation_activity(False)

    def _is_active_translation_task(self, task_token: int) -> bool:
        return (
            self._translation_in_progress
            and self._active_translation_token == task_token
        )

    def _notify_translation_activity(self, active: bool) -> None:
        if self._translation_activity_sink is not None:
            self._translation_activity_sink(active)

    def _cancel_running_translation_task(self) -> None:
        cancel_current = getattr(self._translation_task_runner, "cancel_current", None)
        if not callable(cancel_current):
            return

        try:
            cancel_current()
        except Exception as exc:
            logger.warning("Unable to cancel translation task callback: %s", exc)
            self._log(f"取消后台翻译回调失败：{exc}")

    def _translate_with_optional_auto_fallback(
        self,
        *,
        screenshot: CapturedScreenshot,
        translation_mode: str,
    ) -> TranslationResult:
        try:
            result = self._request_translation(screenshot, translation_mode)
        except Exception as exc:
            if self._should_auto_fallback_to_vision(translation_mode, exc):
                return self._request_translation(screenshot, "vision")
            raise

        if self._should_auto_fallback_empty_ocr_result(translation_mode, result):
            return self._request_translation(screenshot, "vision")

        return result

    def _request_translation(
        self,
        screenshot: CapturedScreenshot,
        translation_mode: str,
    ) -> TranslationResult:
        return self._translation_client.translate_image(
            screenshot=screenshot,
            target_language=self._target_language,
            client_version=self._client_version,
            translation_mode=translation_mode,
        )

    def _get_cached_translation(
        self,
        screenshot: CapturedScreenshot,
        translation_mode: str,
    ) -> TranslationResult | None:
        key = self._translation_cache_key(screenshot, translation_mode)
        result = self._translation_cache.get(key)
        if result is None:
            return None

        self._translation_cache.move_to_end(key)
        return result

    def _store_cached_translation(
        self,
        screenshot: CapturedScreenshot,
        translation_mode: str,
        result: TranslationResult,
    ) -> None:
        key = self._translation_cache_key(screenshot, translation_mode)
        self._translation_cache[key] = result
        self._translation_cache.move_to_end(key)
        while len(self._translation_cache) > _TRANSLATION_CACHE_LIMIT:
            self._translation_cache.popitem(last=False)

    def _translation_cache_key(
        self,
        screenshot: CapturedScreenshot,
        translation_mode: str,
    ) -> tuple[str, int, int, str, str]:
        digest = hashlib.sha256(screenshot.png_bytes).hexdigest()
        return (
            digest,
            screenshot.width,
            screenshot.height,
            self._target_language,
            translation_mode,
        )

    def _should_auto_fallback_to_vision(
        self,
        translation_mode: str,
        exc: Exception,
    ) -> bool:
        if self._translation_mode != "auto" or translation_mode != "ocr_text":
            return False
        if self._translation_speed == "fast":
            return False

        message = str(exc)
        return (
            "OCR 快速模式不可用" in message
            or "Windows OCR 没有可用语言包" in message
            or "ocr_unavailable" in message
        )

    def _should_auto_fallback_empty_ocr_result(
        self,
        translation_mode: str,
        result: TranslationResult,
    ) -> bool:
        if self._translation_mode != "auto" or translation_mode != "ocr_text":
            return False
        if self._translation_speed == "fast":
            return False
        if result.blocks:
            return False

        diagnostics = result.diagnostics
        return diagnostics is not None and diagnostics.translation_mode == "ocr_text"

    def _log_auto_fallback_if_used(
        self,
        requested_translation_mode: str,
        result: TranslationResult,
    ) -> None:
        diagnostics = result.diagnostics
        if (
            self._translation_mode == "auto"
            and requested_translation_mode == "ocr_text"
            and diagnostics is not None
            and diagnostics.translation_mode == "vision"
        ):
            self._log("自动模式兜底：OCR 快速模式未得到可用结果，已改用视觉模型完成。")

    def _clear_active_selection(self) -> None:
        self._active_selection = None

    def _set_status(self, message: str) -> None:
        self._status_sink(message)

    def _log(self, message: str) -> None:
        self._message_sink(message)

    def _notify_state_changed(self) -> None:
        if self._state_changed_sink is not None:
            self._state_changed_sink()

    def _translation_source_screenshot(
        self,
    ) -> tuple[CapturedScreenshot | None, str]:
        current_pin = self._current_pin_screenshot()
        if current_pin is not None:
            return current_pin, "当前贴图"
        return self._state.latest_screenshot, "最近截图（原图）"

    def _current_pin_screenshot(self) -> CapturedScreenshot | None:
        windows = getattr(self._pin_manager, "windows", [])
        if not windows:
            return None

        current_window = windows[-1]
        translation_source = getattr(
            current_window,
            "translation_source_screenshot",
            None,
        )
        if isinstance(translation_source, CapturedScreenshot):
            return translation_source

        current = getattr(current_window, "current_screenshot", None)
        if isinstance(current, CapturedScreenshot):
            return current
        return None

    @classmethod
    def _format_captured_message(
        cls,
        screenshot: CapturedScreenshot,
        annotation_count: int,
    ) -> str:
        return (
            f"截图完成：{screenshot.width} x {screenshot.height} px，"
            f"{cls._format_annotation_summary(annotation_count)}。"
        )

    @staticmethod
    def _format_pin_message(screenshot: CapturedScreenshot) -> str:
        return (
            f"已贴出截图：{screenshot.width} x {screenshot.height} px。"
            "滚轮可缩放，右键可复制/保存/重置/关闭。"
        )

    @staticmethod
    def _format_annotation_summary(annotation_count: int) -> str:
        if annotation_count <= 0:
            return "不包含标注"
        return f"包含 {annotation_count} 个标注"

    @staticmethod
    def _selection_region(selection: ScreenRegion | ScreenshotSelection) -> ScreenRegion:
        if isinstance(selection, ScreenshotSelection):
            return selection.region
        return selection

    @staticmethod
    def _selection_annotations(
        selection: ScreenRegion | ScreenshotSelection,
    ) -> tuple:
        if isinstance(selection, ScreenshotSelection):
            return selection.annotations
        return ()

    @staticmethod
    def _format_translation_summary(result: TranslationResult) -> str:
        return (
            f"翻译结果：{result.request_id}，"
            f"{result.image_width} x {result.image_height} px，"
            f"{len(result.blocks)} 个文本块。"
        )

    @staticmethod
    def _format_translation_diagnostics(
        diagnostics: TranslationDiagnostics,
    ) -> str:
        real_api = "是" if diagnostics.real_api else "否"
        fallback = "（容错）" if diagnostics.parser_fallback_used else ""
        error_suffix = (
            f"，错误类型={diagnostics.error_type}" if diagnostics.error_type else ""
        )
        final_success = "是"
        return (
            "翻译诊断："
            f"provider={diagnostics.provider}，"
            f"模型类型={ClientController._format_diagnostic_model_role(diagnostics.translation_mode)}，"
            f"模型={diagnostics.model}，"
            f"真实 API={real_api}，"
            f"模式={ClientController._format_diagnostic_translation_mode(diagnostics.translation_mode)}，"
            f"文本块={diagnostics.block_count}，"
            f"解析={diagnostics.parser_mode}{fallback}"
            f"{error_suffix}，"
            f"重试={diagnostics.retry_count} 次，"
            f"最终成功={final_success}。"
        )

    @staticmethod
    def _format_extended_translation_diagnostics(
        diagnostics: TranslationDiagnostics,
    ) -> str:
        real_api = "是" if diagnostics.real_api else "否"
        fallback = "（容错）" if diagnostics.parser_fallback_used else ""
        error_suffix = (
            f"，错误类型={diagnostics.error_type}" if diagnostics.error_type else ""
        )
        return (
            "翻译诊断："
            f"provider={diagnostics.provider}，"
            f"模型类型={ClientController._format_diagnostic_model_role(diagnostics.translation_mode)}，"
            f"模型={diagnostics.model}，"
            f"真实 API={real_api}，"
            f"模式={ClientController._format_diagnostic_translation_mode(diagnostics.translation_mode)}，"
            f"文本块={diagnostics.block_count}，"
            f"解析={diagnostics.parser_mode}{fallback}"
            f"{error_suffix}，"
            f"重试={diagnostics.retry_count} 次，"
            "最终成功=是。"
            f"{ClientController._format_translation_image_diagnostics(diagnostics)}"
            f"{ClientController._format_ocr_block_diagnostics(diagnostics)}"
            f"{ClientController._format_translation_timing_diagnostics(diagnostics)}"
        )

    @staticmethod
    def _format_translation_image_diagnostics(
        diagnostics: TranslationDiagnostics,
    ) -> str:
        if diagnostics.upload_image_width is None or diagnostics.upload_image_height is None:
            return ""

        original_size = (
            f"{diagnostics.original_image_width or diagnostics.image_width} x "
            f"{diagnostics.original_image_height or diagnostics.image_height}"
        )
        upload_size = (
            f"{diagnostics.upload_image_width} x {diagnostics.upload_image_height}"
        )
        original_bytes = ClientController._format_bytes(
            diagnostics.original_image_bytes
        )
        upload_bytes = ClientController._format_bytes(diagnostics.upload_image_bytes)
        optimized = "是" if diagnostics.image_optimized else "否"
        error_suffix = (
            f"，压缩异常={diagnostics.image_optimization_error}"
            if diagnostics.image_optimization_error
            else ""
        )
        return (
            f"图片：原图={original_size} / {original_bytes}，"
            f"上传={upload_size} / {upload_bytes}，已优化={optimized}{error_suffix}。"
        )

    @staticmethod
    def _format_translation_timing_diagnostics(
        diagnostics: TranslationDiagnostics,
    ) -> str:
        timing_parts = [
            ("总耗时", diagnostics.client_total_ms),
            ("准备", diagnostics.client_prepare_ms),
            ("HTTP/上传", diagnostics.client_http_ms),
            ("后端", diagnostics.backend_total_ms),
            ("OCR", diagnostics.ocr_ms),
            ("模型", diagnostics.model_call_ms),
            ("文本翻译", diagnostics.text_translation_ms),
            ("解析", diagnostics.parse_ms),
            ("重试模型", diagnostics.retry_model_call_ms),
        ]
        formatted = [
            f"{label}={ClientController._format_duration_ms(value)}"
            for label, value in timing_parts
            if value is not None
        ]
        if not formatted:
            return ""

        return f"耗时：{'，'.join(formatted)}。"

    @staticmethod
    def _format_ocr_block_diagnostics(
        diagnostics: TranslationDiagnostics,
    ) -> str:
        if (
            diagnostics.ocr_raw_block_count is None
            and diagnostics.ocr_merged_block_count is None
            and diagnostics.ocr_prompt_block_count is None
        ):
            return ""

        raw_count = (
            "-"
            if diagnostics.ocr_raw_block_count is None
            else str(diagnostics.ocr_raw_block_count)
        )
        merged_count = (
            "-"
            if diagnostics.ocr_merged_block_count is None
            else str(diagnostics.ocr_merged_block_count)
        )
        prompt_count = (
            "-"
            if diagnostics.ocr_prompt_block_count is None
            else str(diagnostics.ocr_prompt_block_count)
        )
        return (
            f"OCR文本块：原始={raw_count}，合并={merged_count}，"
            f"发送文本模型={prompt_count}。"
        )

    @staticmethod
    def _format_slow_translation_guidance(
        diagnostics: TranslationDiagnostics,
    ) -> str | None:
        total_ms = diagnostics.client_total_ms or diagnostics.backend_total_ms or 0
        if total_ms < _SLOW_TRANSLATION_MS:
            return None

        if diagnostics.translation_mode == "ocr_text":
            ocr_duration = ClientController._format_duration_ms(diagnostics.ocr_ms)
            text_duration = ClientController._format_duration_ms(
                diagnostics.text_translation_ms or diagnostics.model_call_ms
            )
            return (
                "OCR 快速模式耗时较长："
                f"{ClientController._format_duration_ms(total_ms)}。"
                f"OCR={ocr_duration}，文本翻译={text_duration}。"
                "如果 OCR 耗时高，可以缩小截图区域；如果文本翻译耗时高，"
                "可以在 API 配置里切换更快的文本翻译模型。"
            )

        return (
            "本次翻译耗时较长："
            f"{ClientController._format_duration_ms(total_ms)}。"
            "可以尝试截取更小的文字区域、切换 OCR 快速模式，或在 API 配置里切换响应更快的模型。"
        )

    @staticmethod
    def _format_zero_blocks_guidance(
        diagnostics: TranslationDiagnostics | None,
    ) -> str:
        if diagnostics is not None and diagnostics.translation_mode == "ocr_text":
            return (
                "未识别到文本块：可能是截图区域没有文字、OCR 没识别出来，"
                "或模型返回格式异常。可以尝试重新框选更小、更清晰的文字区域，"
                "或切回视觉模型模式。"
            )

        return (
            "未识别到文本块：可能是截图区域没有文字、模型不支持图片理解，"
            "或模型返回格式异常。可以尝试重新框选更小、更清晰的文字区域，"
            "或更换支持视觉理解的模型。"
        )

    def _format_current_translation_mode_label(self) -> str:
        return self._format_translation_mode_label(self._translation_mode)

    @staticmethod
    def _format_translation_mode_label(translation_mode: str) -> str:
        if translation_mode == "auto":
            return "自动选择模式"
        if translation_mode == "ocr_text":
            return "OCR 快速模式"
        return "视觉模型模式"

    def _format_translation_waiting_stage(self, translation_mode: str) -> str:
        if translation_mode == "ocr_text":
            return "翻译阶段：OCR 识别中，随后进入文本模型翻译中。"
        return "翻译阶段：视觉模型识别和翻译中。"

    def _effective_translation_mode_for_screenshot(
        self,
        screenshot: CapturedScreenshot,
    ) -> str:
        if self._translation_mode != "auto":
            return self._translation_mode

        area = screenshot.width * screenshot.height
        area_threshold, width_threshold, height_threshold = (
            self._auto_ocr_thresholds_for_speed()
        )
        if (
            area >= area_threshold
            or screenshot.width >= width_threshold
            or screenshot.height >= height_threshold
        ):
            return "ocr_text"
        return "vision"

    def _auto_ocr_thresholds_for_speed(self) -> tuple[int, int, int]:
        if self._translation_speed == "fast":
            return (
                _FAST_AUTO_OCR_AREA_THRESHOLD,
                _FAST_AUTO_OCR_WIDTH_THRESHOLD,
                _FAST_AUTO_OCR_HEIGHT_THRESHOLD,
            )
        if self._translation_speed == "quality":
            return (
                _QUALITY_AUTO_OCR_AREA_THRESHOLD,
                _QUALITY_AUTO_OCR_WIDTH_THRESHOLD,
                _QUALITY_AUTO_OCR_HEIGHT_THRESHOLD,
            )
        return (
            _AUTO_OCR_AREA_THRESHOLD,
            _AUTO_OCR_WIDTH_THRESHOLD,
            _AUTO_OCR_HEIGHT_THRESHOLD,
        )

    def _format_translation_speed_label(self) -> str:
        if self._translation_speed == "fast":
            return "速度优先"
        if self._translation_speed == "quality":
            return "质量优先"
        return "平衡"

    @staticmethod
    def _normalize_translation_speed(translation_speed: str) -> str:
        if translation_speed in _TRANSLATION_SPEEDS:
            return translation_speed
        return "balanced"

    @staticmethod
    def _format_diagnostic_translation_mode(translation_mode: str) -> str:
        if translation_mode == "ocr_text":
            return "OCR 快速模式"
        if translation_mode == "auto":
            return "自动选择模式"
        return "视觉模型模式"

    @staticmethod
    def _format_diagnostic_model_role(translation_mode: str) -> str:
        if translation_mode == "ocr_text":
            return "文本模型"
        return "视觉模型"

    @staticmethod
    def _format_duration_ms(value: int | None) -> str:
        if value is None:
            return "-"
        if value < 1000:
            return f"{value} ms"
        return f"{value / 1000:.1f} s"

    @staticmethod
    def _format_bytes(value: int | None) -> str:
        if value is None:
            return "-"
        if value < 1024:
            return f"{value} B"
        if value < 1024 * 1024:
            return f"{value / 1024:.1f} KB"
        return f"{value / (1024 * 1024):.1f} MB"

    @staticmethod
    def _format_exception(exc: Exception) -> str:
        message = str(exc).strip()
        if message:
            return message
        return exc.__class__.__name__
