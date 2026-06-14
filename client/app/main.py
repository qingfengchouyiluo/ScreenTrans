from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys

from client.app.config import load_config
from client.app.config import save_hotkeys
from client.app.config import save_target_language
from client.app.config import save_translation_mode
from client.app.config import save_translation_speed
from client.app.config import TARGET_LANGUAGE_OPTIONS
from client.app.config import TRANSLATION_MODE_OPTIONS
from client.app.config import TRANSLATION_SPEED_OPTIONS
from client.app.controller import ClientController
from client.app.hotkeys import (
    HotkeyAction,
    HotkeyMap,
    HotkeyRegistrationResult,
    HotkeyRegistry,
)
from client.app.pinboard.pin_manager import PinManager
from client.app.screenshot.capture import MssScreenCapture
from client.app.screenshot.clipboard import QtScreenshotClipboard
from client.app.screenshot.saver import QtScreenshotSaver
from client.app.screenshot.selector import QtManualSelectionSession
from client.app.single_instance import SingleInstanceLock
from client.app.state import ClientState
from client.app.translation.client import TranslationApiClient
from client.app.translation.history import append_translation_history
from client.app.translation.history import clear_translation_history
from client.app.translation.renderer import TranslationOverlayRenderer
from client.app.translation.worker import QtTranslationTaskRunner
from client.app.ui.tray import ClientMainWindow, create_tray_icon, load_screentrans_icon
from shared.local_server_config import save_local_server_config


logger = logging.getLogger(__name__)

HOTKEY_ACTION_LABELS = {
    HotkeyAction.CAPTURE: "截图",
    HotkeyAction.PIN: "贴图",
    HotkeyAction.TRANSLATE: "翻译",
}

STARTUP_BACKEND_HEALTH_RETRY_COUNT = 10
STARTUP_BACKEND_HEALTH_RETRY_INTERVAL_MS = 1000


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def run_smoke_test() -> int:
    config = load_config()

    from PySide6.QtWidgets import QApplication

    qt_version = QApplication.instance()
    status = "loaded" if qt_version is None else "active"
    print(
        f"client smoke ok: app={config.app_name}; "
        f"version={config.app_version}; qt={status}; "
        f"backend={config.backend_url}; language={config.target_language}; "
        f"translation_mode={config.translation_mode}; "
        f"translation_speed={config.translation_speed}"
    )
    return 0


def run_app() -> int:
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication

    class HotkeyBridge(QObject):
        action_received = Signal(object)

    configure_logging()
    config = load_config()
    instance_lock = SingleInstanceLock()
    if not instance_lock.acquire():
        print("ScreenTrans 客户端已经在运行，本次不会重复启动。")
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(config.app_name)
    app.setApplicationVersion(config.app_version)
    app.setQuitOnLastWindowClosed(False)
    app_icon = load_screentrans_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    state = ClientState()
    window = ClientMainWindow(config)
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    translation_client = TranslationApiClient(config.backend_url)
    pin_manager = PinManager(message_sink=window.record_system_message)
    slow_translation_timer = QTimer(window)
    slow_translation_timer.setSingleShot(True)
    provider_check_runner = QtTranslationTaskRunner()
    provider_check_active = {"active": False}

    def handle_translation_slow_warning() -> None:
        if not controller.translation_in_progress:
            return

        if controller.active_translation_mode == "ocr_text":
            message = (
                "OCR 快速模式仍在进行中：可能慢在 OCR 识别或文本模型翻译。"
                "可以尝试缩小截图区域，或在 API 配置里切换更快的文本翻译模型。"
            )
            window.set_status_message("OCR 快速模式仍在翻译中，可继续等待或取消。")
            window.record_system_message(message)

    def refresh_pinboard_status() -> None:
        window.update_pinboard_status(
            screenshot=state.latest_screenshot,
            translated_screenshot=state.latest_translated_screenshot,
            request_id=state.latest_translation_request_id,
            pin_count=len(pin_manager.windows),
            cache_count=controller.translation_cache_entry_count,
        )

    def handle_translation_activity(active: bool) -> None:
        window.set_translation_active(active)
        if active and controller.active_translation_mode == "ocr_text":
            slow_translation_timer.start(15_000)
        else:
            slow_translation_timer.stop()

    slow_translation_timer.timeout.connect(handle_translation_slow_warning)

    def handle_translation_result(result) -> None:
        window.set_last_request_id(result.request_id)
        try:
            entries = append_translation_history(
                config.translation_history_path,
                result,
            )
        except Exception as exc:
            logger.exception("Unable to save translation history")
            window.record_system_message(f"保存翻译记录失败：{exc}")
            return

        window.set_translation_history(entries)
        window.record_system_message("已保存最近翻译记录。")

    controller = ClientController(
        state=state,
        message_sink=window.record_system_message,
        status_sink=window.set_status_message,
        selection_factory=QtManualSelectionSession,
        screen_capture=MssScreenCapture(),
        pin_manager=pin_manager,
        clipboard=QtScreenshotClipboard(),
        screenshot_saver=QtScreenshotSaver(),
        translation_client=translation_client,
        translation_renderer=TranslationOverlayRenderer(),
        translation_task_runner=QtTranslationTaskRunner(),
        target_language=config.target_language,
        translation_mode=config.translation_mode,
        translation_speed=config.translation_speed,
        client_version=config.app_version,
        translation_result_sink=handle_translation_result,
        state_changed_sink=refresh_pinboard_status,
        translation_activity_sink=handle_translation_activity,
    )

    def handle_target_language_changed(target_language: str) -> None:
        controller.set_target_language(target_language)
        try:
            save_target_language(config.settings_path, target_language)
        except Exception as exc:
            logger.exception("Unable to save target language")
            window.record_system_message(f"保存目标语言失败：{exc}")
            return

        label = TARGET_LANGUAGE_OPTIONS.get(target_language, target_language)
        window.record_system_message(f"目标语言已保存：{label} ({target_language})。")

    def handle_translation_mode_changed(translation_mode: str) -> None:
        controller.set_translation_mode(translation_mode)
        try:
            save_translation_mode(config.settings_path, translation_mode)
        except Exception as exc:
            logger.exception("Unable to save translation mode")
            window.record_system_message(f"保存翻译模式失败：{exc}")
            return

        label = TRANSLATION_MODE_OPTIONS.get(translation_mode, translation_mode)
        window.record_system_message(f"翻译模式已保存：{label} ({translation_mode})。")

    def handle_translation_speed_changed(translation_speed: str) -> None:
        controller.set_translation_speed(translation_speed)
        try:
            save_translation_speed(config.settings_path, translation_speed)
        except Exception as exc:
            logger.exception("Unable to save translation speed")
            window.record_system_message(f"保存速度策略失败：{exc}")
            return

        label = TRANSLATION_SPEED_OPTIONS.get(translation_speed, translation_speed)
        window.record_system_message(f"速度策略已保存：{label} ({translation_speed})。")

    def refresh_backend_health() -> bool:
        try:
            health = translation_client.get_backend_health()
        except Exception as exc:
            window.set_backend_unavailable()
            window.record_system_message(f"后端状态不可用：{exc}")
            return False

        window.set_backend_health(health)
        real_api = "是" if health.real_api else "否"
        configured = "完整" if health.provider_configured else "不完整"
        window.record_system_message(
            "后端已连接："
            f"provider={health.provider}；真实 API={real_api}；"
            f"配置={configured}；模型={health.openai_compatible_model or '无'}。"
            f"文本模型={health.openai_compatible_effective_text_model or '无'}；"
            f"文本超时={health.openai_compatible_text_timeout_seconds:g} 秒；"
            f"文本重试={'开启' if health.openai_compatible_text_retry_enabled else '关闭'}。"
        )
        return True

    def refresh_backend_health_with_startup_retry(
        attempts_remaining: int = STARTUP_BACKEND_HEALTH_RETRY_COUNT,
    ) -> None:
        if refresh_backend_health():
            return

        if attempts_remaining <= 0:
            return

        QTimer.singleShot(
            STARTUP_BACKEND_HEALTH_RETRY_INTERVAL_MS,
            lambda: refresh_backend_health_with_startup_retry(attempts_remaining - 1),
        )

    def handle_provider_check() -> None:
        if provider_check_active["active"]:
            window.record_system_message("API 自检正在进行中，请稍候。")
            return

        provider_check_active["active"] = True
        window.set_provider_check_active(True)
        window.set_status_message("正在测试 API 连接...")
        window.record_system_message("正在测试 API 连接，请稍候。")

        def finish_provider_check() -> None:
            provider_check_active["active"] = False
            window.set_provider_check_active(False)

        def handle_provider_check_success(result) -> None:
            finish_provider_check()
            status = "通过" if result.ok else "失败"
            detail_parts = [
                f"provider={result.provider}",
                f"真实 API={'是' if result.real_api else '否'}",
                f"模型={result.model or '无'}",
                f"耗时={result.elapsed_ms} ms",
            ]
            if result.base_url:
                detail_parts.append(f"Base URL={result.base_url}")
            if result.error_type:
                detail_parts.append(f"错误类型={result.error_type}")
            message = f"API 自检{status}：{'；'.join(detail_parts)}。{result.message}"
            window.set_status_message(message)
            window.record_system_message(message)

        def handle_provider_check_failure(exc: Exception) -> None:
            finish_provider_check()
            logger.exception("Provider check failed")
            window.set_status_message("API 自检失败。")
            window.record_system_message(f"API 自检失败：{exc}")

        try:
            provider_check_runner.start(
                translation_client.check_provider,
                handle_provider_check_success,
                handle_provider_check_failure,
            )
        except Exception as exc:
            finish_provider_check()
            logger.exception("Provider check task failed to start")
            window.set_status_message("API 自检启动失败。")
            window.record_system_message(f"API 自检启动失败：{exc}")

    def handle_api_config_save(local_config) -> None:
        try:
            save_local_server_config(config.local_server_config_path, local_config)
        except Exception as exc:
            logger.exception("Unable to save API configuration")
            window.set_api_config_save_result(f"保存 API 配置失败：{exc}")
            window.record_system_message(f"保存 API 配置失败：{exc}")
            return

        controller.clear_translation_cache("API 配置已保存")
        window.set_api_config_save_result("API 配置已保存，正在让后端重新加载配置。")
        window.record_system_message("API 配置已保存，正在让后端重新加载配置。")
        try:
            health = translation_client.reload_backend_config()
        except Exception as exc:
            logger.exception("Unable to reload backend API configuration")
            window.set_api_config_save_result(
                "API 配置已保存到本地，但后端自动重载失败。请重新运行 Start ScreenTrans.bat。"
            )
            window.record_system_message(
                "后端自动重载配置失败。请手动重启后端或重新运行 Start ScreenTrans.bat。"
                f"详情：{exc}"
            )
            return

        window.set_backend_health(health)
        window.set_api_config_save_result("API 配置已保存，并已通知后端重新加载。")
        window.record_system_message(
            "后端已重新加载 API 配置："
            f"provider={health.provider}；模型={health.openai_compatible_model or '无'}；"
            f"文本模型={health.openai_compatible_effective_text_model or '无'}。"
        )

    def handle_readme_open(readme_path: Path) -> None:
        resolved_path = Path(readme_path)
        if not resolved_path.exists():
            window.record_system_message(f"未找到使用说明：{resolved_path}")
            return

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved_path)))
        if not opened:
            window.record_system_message(f"无法打开使用说明：{resolved_path}")

    def handle_app_folder_open(folder_path: Path) -> None:
        resolved_path = Path(folder_path)
        if not resolved_path.exists():
            window.record_system_message(f"未找到软件目录：{resolved_path}")
            return

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved_path)))
        if not opened:
            window.record_system_message(f"无法打开软件目录：{resolved_path}")

    def handle_close_all_pins() -> None:
        pin_manager.close_all()
        refresh_pinboard_status()
        window.record_system_message("已关闭所有贴图窗口。")

    def handle_clear_translation_cache() -> None:
        controller.clear_translation_cache("手动清理", log_when_empty=True)
        refresh_pinboard_status()

    def handle_clear_translation_history() -> None:
        try:
            entries = clear_translation_history(config.translation_history_path)
        except Exception as exc:
            logger.exception("Unable to clear translation history")
            window.record_system_message(f"清空翻译历史失败：{exc}")
            return

        window.set_translation_history(entries)
        window.record_system_message("已清空本地翻译历史记录。")

    window.target_language_changed.connect(handle_target_language_changed)
    window.translation_mode_changed.connect(handle_translation_mode_changed)
    window.translation_speed_changed.connect(handle_translation_speed_changed)
    window.api_config_save_requested.connect(handle_api_config_save)
    window.backend_test_requested.connect(refresh_backend_health)
    window.provider_check_requested.connect(handle_provider_check)
    window.readme_open_requested.connect(handle_readme_open)
    window.app_folder_open_requested.connect(handle_app_folder_open)
    window.capture_requested.connect(
        lambda: controller.handle_hotkey_action(HotkeyAction.CAPTURE)
    )
    window.pin_latest_requested.connect(
        lambda: controller.handle_hotkey_action(HotkeyAction.PIN)
    )
    window.translate_latest_requested.connect(
        lambda: controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    )
    window.cancel_translation_requested.connect(controller.cancel_translation)
    window.close_all_pins_requested.connect(handle_close_all_pins)
    window.clear_translation_cache_requested.connect(handle_clear_translation_cache)
    window.clear_translation_history_requested.connect(handle_clear_translation_history)
    bridge = HotkeyBridge()
    bridge.action_received.connect(controller.handle_hotkey_action)

    active_registry: dict[str, HotkeyRegistry | None] = {"registry": None}

    def stop_active_hotkey_registry() -> None:
        registry = active_registry["registry"]
        if registry is not None:
            registry.stop()

    def start_hotkey_registry(hotkeys: HotkeyMap) -> None:
        stop_active_hotkey_registry()
        registry = HotkeyRegistry(
            on_action=bridge.action_received.emit,
            hotkeys=hotkeys,
        )
        active_registry["registry"] = registry
        try:
            result = registry.start()
        except Exception as exc:
            logger.exception("Unable to register global hotkeys")
            window.record_system_message(f"全局热键不可用：{exc}")
            return

        _record_hotkey_registration_result(window.record_system_message, result)

    def handle_hotkeys_save(hotkeys: HotkeyMap) -> None:
        try:
            save_hotkeys(config.settings_path, hotkeys)
        except Exception as exc:
            logger.exception("Unable to save hotkeys")
            window.record_system_message(f"保存热键失败：{exc}")
            return

        window.record_system_message(
            "热键设置已保存："
            f"截图={hotkeys.capture}；贴图={hotkeys.pin}；翻译={hotkeys.translate}。"
        )
        start_hotkey_registry(hotkeys)

    app.aboutToQuit.connect(stop_active_hotkey_registry)
    app.aboutToQuit.connect(instance_lock.release)
    app.aboutToQuit.connect(provider_check_runner.cancel_current)
    window.hotkeys_save_requested.connect(handle_hotkeys_save)
    start_hotkey_registry(config.hotkeys)

    window.hotkey_bridge = bridge
    window.hotkey_registry_holder = active_registry
    window.client_instance_lock = instance_lock
    window.client_state = state
    window.client_controller = controller

    tray = create_tray_icon(app, window, app_icon)
    if tray is not None:
        tray.show()

    window.show()
    QTimer.singleShot(0, refresh_backend_health_with_startup_retry)
    exit_code = app.exec()
    instance_lock.release()
    return exit_code


def _record_hotkey_registration_result(
    record_message,
    result: HotkeyRegistrationResult,
) -> None:
    if result.registered:
        parts = [
            f"{HOTKEY_ACTION_LABELS[action]}={hotkey}"
            for action, hotkey in result.registered.items()
        ]
        record_message(f"全局热键已注册：{'；'.join(parts)}。")
    else:
        record_message("没有可用的全局热键，请检查热键设置。")

    for error in result.errors:
        label = HOTKEY_ACTION_LABELS[error.action]
        record_message(f"{label}热键 {error.hotkey} 注册失败：{error.message}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ScreenTrans client")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Load client dependencies and configuration, then exit.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.smoke_test:
        return run_smoke_test()
    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
