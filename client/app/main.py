from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys

from client.app.config import load_config
from client.app.config import save_target_language
from client.app.config import TARGET_LANGUAGE_OPTIONS
from client.app.controller import ClientController
from client.app.hotkeys import HotkeyAction, HotkeyRegistry
from client.app.pinboard.pin_manager import PinManager
from client.app.pinboard.preview_manager import PreviewManager
from client.app.screenshot.capture import MssScreenCapture
from client.app.screenshot.selector import QtManualSelectionSession
from client.app.state import ClientState
from client.app.translation.client import TranslationApiClient
from client.app.translation.renderer import TranslationOverlayRenderer
from client.app.translation.worker import QtTranslationTaskRunner
from client.app.ui.tray import ClientMainWindow, create_tray_icon, load_screentrans_icon
from shared.local_server_config import save_local_server_config


logger = logging.getLogger(__name__)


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
        f"backend={config.backend_url}; language={config.target_language}"
    )
    return 0


def run_app() -> int:
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication

    class HotkeyBridge(QObject):
        action_received = Signal(object)

    configure_logging()
    config = load_config()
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
    pin_manager = PinManager()

    def refresh_client_views() -> None:
        window.set_translation_history(state.translation_history)
        window.update_pinboard_status(
            screenshot=state.latest_screenshot,
            translated_screenshot=state.latest_translated_screenshot,
            request_id=state.latest_translation_request_id,
            pin_count=len(pin_manager.windows),
        )

    controller = ClientController(
        state=state,
        message_sink=window.record_system_message,
        status_sink=window.set_status_message,
        selection_factory=QtManualSelectionSession,
        screen_capture=MssScreenCapture(),
        pin_manager=pin_manager,
        preview_manager=PreviewManager(),
        translation_client=translation_client,
        translation_renderer=TranslationOverlayRenderer(),
        translation_task_runner=QtTranslationTaskRunner(),
        target_language=config.target_language,
        client_version=config.app_version,
        translation_result_sink=lambda result: window.set_last_request_id(
            result.request_id
        ),
        provider_getter=lambda: window.provider_label.text(),
        state_changed_sink=refresh_client_views,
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

    def refresh_backend_health() -> None:
        try:
            health = translation_client.get_backend_health()
        except Exception as exc:
            window.set_backend_unavailable()
            window.record_system_message(f"后端状态不可用：{exc}")
            return

        window.set_backend_health(health)
        real_api = "是" if health.real_api else "否"
        configured = "完整" if health.provider_configured else "不完整"
        window.record_system_message(
            "后端已连接："
            f"provider={health.provider}；真实 API={real_api}；"
            f"配置={configured}；模型={health.openai_compatible_model or '无'}。"
        )

    def handle_api_config_save(local_config) -> None:
        try:
            save_local_server_config(config.local_server_config_path, local_config)
        except Exception as exc:
            logger.exception("Unable to save API configuration")
            window.record_system_message(f"保存 API 配置失败：{exc}")
            return

        window.record_system_message(
            "API 配置已保存。请重启后端，让后端读取新的配置。"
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

    def handle_history_repin(entry) -> None:
        try:
            pin_manager.pin(
                entry.translated_screenshot,
                alternate_screenshot=entry.original_screenshot,
            )
        except Exception as exc:
            logger.exception("Unable to repin history translation")
            window.record_system_message(f"重新贴图失败：{exc}")
            return

        refresh_client_views()
        window.record_system_message(f"已重新贴出翻译结果：{entry.request_id}")

    def handle_close_all_pins() -> None:
        pin_manager.close_all()
        refresh_client_views()
        window.record_system_message("已关闭所有贴图窗口。")

    window.target_language_changed.connect(handle_target_language_changed)
    window.api_config_save_requested.connect(handle_api_config_save)
    window.backend_test_requested.connect(refresh_backend_health)
    window.readme_open_requested.connect(handle_readme_open)
    window.repin_translation_requested.connect(handle_history_repin)
    window.pin_latest_requested.connect(
        lambda: controller.handle_hotkey_action(HotkeyAction.PIN)
    )
    window.translate_latest_requested.connect(
        lambda: controller.handle_hotkey_action(HotkeyAction.TRANSLATE)
    )
    window.close_all_pins_requested.connect(handle_close_all_pins)
    bridge = HotkeyBridge()
    bridge.action_received.connect(controller.handle_hotkey_action)

    registry = HotkeyRegistry(on_action=bridge.action_received.emit)
    app.aboutToQuit.connect(registry.stop)

    try:
        registry.start()
        window.record_system_message("全局热键已注册：F1、F2、F3。")
    except Exception as exc:
        logger.exception("Unable to register global hotkeys")
        window.record_system_message(f"全局热键不可用：{exc}")

    window.hotkey_bridge = bridge
    window.hotkey_registry = registry
    window.client_state = state
    window.client_controller = controller

    tray = create_tray_icon(app, window, app_icon)
    if tray is not None:
        tray.show()

    window.show()
    QTimer.singleShot(0, refresh_backend_health)
    return app.exec()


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
