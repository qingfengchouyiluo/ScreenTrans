from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Callable


ShellOpen = Callable[[Path, Path], None]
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
    shell_open: ShellOpen | None = None,
    message_sink: MessageSink | None = None,
) -> int:
    root = package_root or package_root_from_runtime()
    batch_launcher = root / "Start ScreenTrans.bat"
    sink = message_sink or _show_error_message

    if not batch_launcher.exists():
        sink(f"未找到启动入口：{batch_launcher}")
        return 1

    opener = shell_open or shell_open_file
    try:
        opener(batch_launcher, root)
    except Exception as exc:
        sink(f"无法启动 ScreenTrans：{exc}")
        return 1

    return 0


def shell_open_file(file_path: Path, working_directory: Path) -> None:
    if sys.platform == "win32":
        _windows_shell_execute(file_path, working_directory)
        return

    subprocess.Popen([str(file_path)], cwd=str(working_directory))


def _windows_shell_execute(file_path: Path, working_directory: Path) -> None:
    import ctypes

    result = ctypes.windll.shell32.ShellExecuteW(
        None,
        "open",
        str(file_path),
        None,
        str(working_directory),
        1,
    )
    if int(result) <= 32:
        raise OSError(f"ShellExecuteW failed with code {int(result)}")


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
