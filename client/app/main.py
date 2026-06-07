from __future__ import annotations

import argparse
import sys

from client.app.config import load_config
from client.app.ui.tray import ClientMainWindow, create_tray_icon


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
    from PySide6.QtWidgets import QApplication

    config = load_config()
    app = QApplication(sys.argv)
    app.setApplicationName(config.app_name)
    app.setApplicationVersion(config.app_version)
    app.setQuitOnLastWindowClosed(False)

    window = ClientMainWindow(config)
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

