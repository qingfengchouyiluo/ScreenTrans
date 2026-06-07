from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build-windows.ps1"


def test_build_windows_dry_run_reports_expected_artifacts():
    result = _run_build_windows("-DryRun")

    assert result.returncode == 0
    assert "DryRun: would build ScreenshotTranslator.exe" in result.stdout
    assert "DryRun: would build ScreenshotTranslatorBackend.exe" in result.stdout
    assert "DryRun: would write start-packaged.ps1" in result.stdout
    assert "dist\\windows\\ScreenshotTranslator" in result.stdout


def test_build_windows_script_does_not_embed_api_keys():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "OPENAI_COMPATIBLE_API_KEY" not in content
    assert "CPAMC_API_KEY" not in content
    assert "OPENAI_API_KEY" not in content
    assert "sk-" not in content


def _run_build_windows(*args: str) -> subprocess.CompletedProcess[str]:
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
        errors="replace",
        text=True,
        timeout=30,
    )
