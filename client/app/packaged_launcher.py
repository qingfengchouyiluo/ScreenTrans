from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Callable


StartProcess = Callable[..., object]
MessageSink = Callable[[str], None]


def package_root_from_runtime() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[2] / "dist" / "windows" / "ScreenTrans-portable"


def windows_no_window_flag() -> int:
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def find_powershell() -> str | None:
    return shutil.which("powershell") or shutil.which("pwsh")


def launch_packaged_app(
    *,
    package_root: Path | None = None,
    powershell_path: str | None = None,
    start_process: StartProcess | None = None,
    message_sink: MessageSink | None = None,
) -> int:
    root = package_root or package_root_from_runtime()
    script = root / "start-packaged.ps1"
    sink = message_sink or _show_error_message

    if not script.exists():
        sink(f"未找到启动脚本：{script}")
        return 1

    powershell = powershell_path or find_powershell()
    if not powershell:
        sink("未找到 PowerShell，无法启动 ScreenTrans。")
        return 1

    command = [
        powershell,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    ]
    process_starter = start_process or subprocess.Popen
    process_starter(
        command,
        cwd=str(root),
        creationflags=windows_no_window_flag(),
    )
    return 0


def run_smoke_test() -> int:
    print("launcher smoke ok: app=ScreenTrans")
    return 0


def _show_error_message(message: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "ScreenTrans", 0x10)
    except Exception:
        print(message, file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ScreenTrans packaged launcher")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Load launcher dependencies and exit.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.smoke_test:
        return run_smoke_test()
    return launch_packaged_app()


if __name__ == "__main__":
    raise SystemExit(main())
