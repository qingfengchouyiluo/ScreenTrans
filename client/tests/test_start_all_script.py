from __future__ import annotations

import shutil
import socket
import subprocess
import os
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


def test_start_all_dry_run_restart_reports_process_cleanup():
    port = _find_available_port()

    result = _run_start_all("-BackendPort", str(port), "-Restart", "-DryRun")

    assert result.returncode == 0
    assert "DryRun: would stop local ScreenTrans client/backend processes" in result.stdout
    assert "DryRun: would start backend" in result.stdout
    assert "DryRun: would start client" in result.stdout


def test_start_all_dry_run_reuses_venv_from_another_git_worktree(tmp_path):
    worktree_root = tmp_path / "ui worktree"
    main_root = tmp_path / "main checkout"
    script_path = worktree_root / "scripts" / "start-all.ps1"
    main_python = main_root / ".venv" / "Scripts" / "python.exe"
    fake_git = tmp_path / "bin" / "git.cmd"

    script_path.parent.mkdir(parents=True)
    script_path.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    main_python.parent.mkdir(parents=True)
    main_python.write_text("", encoding="utf-8")
    fake_git.parent.mkdir(parents=True)
    fake_git.write_text(
        "\n".join(
            [
                "@echo off",
                'if "%1"=="worktree" if "%2"=="list" if "%3"=="--porcelain" (',
                f"echo worktree {main_root}",
                "echo HEAD 0000000000000000000000000000000000000000",
                "echo.",
                f"echo worktree {worktree_root}",
                "echo HEAD 1111111111111111111111111111111111111111",
                "exit /b 0",
                ")",
                "exit /b 1",
            ]
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["PATH"] = f"{fake_git.parent}{os.pathsep}{env['PATH']}"
    result = _run_start_all("-DryRun", script=script_path, cwd=worktree_root, env=env)

    assert result.returncode == 0
    assert f"DryRun: python={main_python}" in result.stdout


def test_start_all_script_does_not_embed_api_keys():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "OPENAI_COMPATIBLE_API_KEY" not in content
    assert "CPAMC_API_KEY" not in content
    assert "OPENAI_API_KEY" not in content
    assert "sk-" not in content


def test_start_all_script_compares_text_timeout_and_retry_config():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "openai_compatible_text_timeout_seconds" in content
    assert "openai_compatible_text_retry_enabled" in content
    assert "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS" in content
    assert "OPENAI_COMPATIBLE_TEXT_RETRY" in content
    assert "ExpectedTextTimeout" in content
    assert "ExpectedTextRetry" in content


def _run_start_all(
    *args: str,
    script: Path = SCRIPT,
    cwd: Path = ROOT,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    assert powershell is not None
    return subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            *args,
        ],
        cwd=cwd,
        env=env,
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
