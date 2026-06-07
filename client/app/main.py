from __future__ import annotations

import argparse
import logging
import sys

from client.app.config import load_config
from client.app.hotkeys import HotkeyRegistry
from client.app.ui.tray import ClientMainWindow, create_tray_icon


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
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication

    class HotkeyBridge(QObject):
        action_received = Signal(object)

    configure_logging()
    config = load_config()
    app = QApplication(sys.argv)
    app.setApplicationName(config.app_name)
    app.setApplicationVersion(config.app_version)
    app.setQuitOnLastWindowClosed(False)

    window = ClientMainWindow(config)
    bridge = HotkeyBridge()
    bridge.action_received.connect(window.record_hotkey_action)

    registry = HotkeyRegistry(on_action=bridge.action_received.emit)
    app.aboutToQuit.connect(registry.stop)

    try:
        registry.start()
        window.record_system_message("Global hotkeys registered: F1, F2, F3.")
    except Exception as exc:
        logger.exception("Unable to register global hotkeys")
        window.record_system_message(f"Global hotkeys unavailable: {exc}")

    window.hotkey_bridge = bridge
    window.hotkey_registry = registry

    tray = create_tray_icon(app, window)
    if tray is not None:
        tray.show()

    window.show()
    return app.exec()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Windows Screenshot Translator client")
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
