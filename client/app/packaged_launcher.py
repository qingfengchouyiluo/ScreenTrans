from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Callable
from urllib.error import URLError
from urllib.request import urlopen

from shared.local_server_config import (
    LocalServerConfig,
    default_local_server_config_path,
    load_local_server_config,
)


StartupRunner = Callable[[Path], None]
MessageSink = Callable[[str], None]

BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000
BACKEND_URL = f"http://{BACKEND_HOST}:{BACKEND_PORT}"
CLIENT_BUNDLE_EXE = Path("app") / "ScreenTrans.exe"
BACKEND_BUNDLE_EXE = Path("backend") / "ScreenTransBackend.exe"


def package_root_from_runtime() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[2] / "dist" / "windows" / "ScreenTrans-portable"


def windows_no_window_flag() -> int:
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def windows_detached_process_flags() -> int:
    if sys.platform != "win32":
        return 0

    return int(getattr(subprocess, "DETACHED_PROCESS", 0)) | int(
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )


def windows_detached_no_window_flags() -> int:
    return windows_detached_process_flags() | windows_no_window_flag()


def launch_packaged_app(
    *,
    package_root: Path | None = None,
    startup_runner: StartupRunner | None = None,
    message_sink: MessageSink | None = None,
) -> int:
    root = package_root or package_root_from_runtime()
    sink = message_sink or _show_error_message

    try:
        runner = startup_runner or run_packaged_startup
        runner(root)
    except Exception as exc:
        sink(f"无法启动 ScreenTrans：{exc}")
        return 1

    return 0


def run_packaged_startup(root: Path) -> None:
    client_exe = _resolve_packaged_executable(
        root,
        CLIENT_BUNDLE_EXE,
        "ScreenTrans.exe",
    )
    backend_exe = _resolve_packaged_executable(
        root,
        BACKEND_BUNDLE_EXE,
        "ScreenTransBackend.exe",
    )
    _require_file(client_exe, "客户端程序")
    _require_file(backend_exe, "后端程序")

    config, backend_environment = _load_local_server_config_and_environment(root)
    _start_client(client_exe, root)

    if _is_tcp_port_open(BACKEND_HOST, BACKEND_PORT):
        health = _get_backend_health()
        if _backend_matches_local_config(health, config):
            return

        if _restart_existing_screentrans_backend(health):
            _start_backend(backend_exe, root, backend_environment)
        return

    _start_backend(backend_exe, root, backend_environment)


def _resolve_packaged_executable(
    root: Path,
    bundled_relative_path: Path,
    legacy_executable_name: str,
) -> Path:
    bundled_path = root / bundled_relative_path
    if bundled_path.exists():
        return bundled_path

    return root / legacy_executable_name


def _require_file(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"未找到{label}：{path}")


def _load_local_server_config_and_environment(
    root: Path,
) -> tuple[LocalServerConfig, dict[str, str]]:
    config_path = (
        default_local_server_config_path()
        if getattr(sys, "frozen", False)
        else root / "scripts" / "server.local.ps1"
    )
    config = load_local_server_config(config_path)
    environment = os.environ.copy()
    environment.update(
        {
            "TRANSLATION_PROVIDER": config.provider,
            "OPENAI_COMPATIBLE_BASE_URL": config.base_url,
            "OPENAI_COMPATIBLE_API_KEY": config.api_key,
            "OPENAI_COMPATIBLE_MODEL": config.model,
            "OPENAI_COMPATIBLE_TEXT_MODEL": config.text_model,
            "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS": _format_seconds(
                config.text_timeout_seconds
            ),
            "OPENAI_COMPATIBLE_TEXT_RETRY": (
                "true" if config.text_retry_enabled else "false"
            ),
        }
    )
    return config, environment


def _start_client(client_exe: Path, root: Path) -> None:
    subprocess.Popen(
        [str(client_exe)],
        cwd=str(client_exe.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=windows_detached_process_flags(),
    )


def _start_backend(backend_exe: Path, root: Path, environment: dict[str, str]) -> None:
    subprocess.Popen(
        [
            str(backend_exe),
            "--host",
            BACKEND_HOST,
            "--port",
            str(BACKEND_PORT),
        ],
        cwd=str(backend_exe.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=windows_detached_no_window_flags(),
        env=environment,
    )


def _is_tcp_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _get_backend_health() -> dict[str, object] | None:
    try:
        with urlopen(f"{BACKEND_URL}/health", timeout=3) as response:
            payload = response.read().decode("utf-8")
    except (OSError, URLError):
        return None

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return None

    return data if isinstance(data, dict) else None


def _backend_matches_local_config(
    health: dict[str, object] | None,
    config: LocalServerConfig,
) -> bool:
    if health is None or health.get("app") != "ScreenTrans API":
        return False

    expected_provider = config.provider.strip().lower() or "mock"
    running_provider = str(health.get("provider", "")).strip().lower()
    if running_provider != expected_provider:
        return False

    if expected_provider not in {"openai_compatible", "cpamc"}:
        return True

    return (
        str(health.get("openai_compatible_base_url", "")).strip() == config.base_url
        and str(health.get("openai_compatible_model", "")).strip() == config.model
        and str(health.get("openai_compatible_text_model", "")).strip() == config.text_model
        and _float_matches(
            health.get("openai_compatible_text_timeout_seconds"),
            config.text_timeout_seconds,
        )
        and bool(health.get("openai_compatible_text_retry_enabled"))
        is bool(config.text_retry_enabled)
    )


def _restart_existing_screentrans_backend(health: dict[str, object] | None) -> bool:
    if health is None or health.get("app") != "ScreenTrans API":
        return False

    process_id = _backend_listener_process_id(BACKEND_PORT)
    if process_id is None:
        return False

    _kill_process(process_id)
    time.sleep(0.8)
    return True


def _backend_listener_process_id(port: int) -> int | None:
    try:
        output = subprocess.check_output(
            ["netstat", "-ano", "-p", "tcp"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=windows_no_window_flag() if sys.platform == "win32" else 0,
        )
    except (OSError, subprocess.SubprocessError):
        return None

    suffix = f":{port}"
    for line in output.splitlines():
        columns = line.split()
        if len(columns) < 5 or columns[0] != "TCP":
            continue

        local_address = columns[1]
        state = columns[3]
        if state != "LISTENING" or not local_address.endswith(suffix):
            continue

        try:
            return int(columns[4])
        except ValueError:
            return None

    return None


def _kill_process(process_id: int) -> None:
    subprocess.run(
        ["taskkill", "/PID", str(process_id), "/F"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=windows_no_window_flag() if sys.platform == "win32" else 0,
    )


def _float_matches(value: object, expected: float) -> bool:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return False

    return abs(parsed - expected) <= 0.001


def _format_seconds(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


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

    exit_code = launch_packaged_app()
    if exit_code == 0 and getattr(sys, "frozen", False):
        os._exit(0)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
