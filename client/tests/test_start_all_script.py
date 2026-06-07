from __future__ import annotations

import shutil
import socket
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "start-all.ps1"


def test_start_all_dry_run_starts_backend_when_port_is_closed():
    port = _find_available_port()

    result = _run_start_all("-BackendPort", str(port), "-DryRun")

    assert result.returncode == 0
    assert "后端未运行，准备启动后端" in result.stdout
    assert "DryRun: would start backend" in result.stdout
    assert "DryRun: would start client" in result.stdout


def test_start_all_dry_run_skips_backend_when_port_is_open():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        result = _run_start_all("-BackendPort", str(port), "-DryRun")

    assert result.returncode == 0
    assert "检测到后端已经运行" in result.stdout
    assert "DryRun: would start backend" not in result.stdout
    assert "DryRun: would start client" in result.stdout


def test_start_all_script_does_not_embed_api_keys():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "OPENAI_COMPATIBLE_API_KEY" not in content
    assert "CPAMC_API_KEY" not in content
    assert "OPENAI_API_KEY" not in content
    assert "sk-" not in content


def _run_start_all(*args: str) -> subprocess.CompletedProcess[str]:
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    assert powershell is not None
    return subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            *args,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        encoding="utf-8",
        text=True,
        timeout=30,
    )


def _find_available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])
