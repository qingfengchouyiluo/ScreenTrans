from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
from typing import Callable


PowerShellRunner = Callable[[Path, Path], None]
MessageSink = Callable[[str], None]


def package_root_from_runtime() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[2] / "dist" / "windows" / "ScreenTrans-portable"


def windows_no_window_flag() -> int:
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def launch_packaged_app(
    *,
    package_root: Path | None = None,
    powershell_runner: PowerShellRunner | None = None,
    message_sink: MessageSink | None = None,
) -> int:
    root = package_root or package_root_from_runtime()
    packaged_script = root / "start-packaged.ps1"
    sink = message_sink or _show_error_message

    if not packaged_script.exists():
        sink(f"未找到启动入口：{packaged_script}")
        return 1

    runner = powershell_runner or run_powershell_script_hidden
    try:
        runner(packaged_script, root)
    except Exception as exc:
        sink(f"无法启动 ScreenTrans：{exc}")
        return 1

    return 0


def run_powershell_script_hidden(script_path: Path, working_directory: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen(
            [
                _windows_powershell_exe(),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
            ],
            cwd=str(working_directory),
            creationflags=windows_no_window_flag(),
        )
        return

    subprocess.Popen(
        [
            "pwsh",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script_path),
        ],
        cwd=str(working_directory),
    )


def _windows_powershell_exe() -> str:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    powershell = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if powershell.exists():
        return str(powershell)

    return "powershell.exe"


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
