from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build-windows.ps1"
PORTABLE_README = ROOT / "docs" / "windows-portable-readme.txt"


def test_build_windows_dry_run_reports_expected_artifacts():
    result = _run_build_windows("-DryRun")

    assert result.returncode == 0
    assert "DryRun: would build ScreenTrans.exe" in result.stdout
    assert "DryRun: would build ScreenTransBackend.exe" in result.stdout
    assert "DryRun: would write start-packaged.ps1" in result.stdout
    assert "DryRun: would write Start ScreenTrans.bat" in result.stdout
    assert "DryRun: would write README.txt" in result.stdout
    assert "DryRun: would create portable package directory" in result.stdout
    assert "DryRun: would create portable zip" in result.stdout
    assert "dist\\windows\\ScreenTrans" in result.stdout
    assert "dist\\windows\\ScreenTrans-portable" in result.stdout
    assert "dist\\windows\\ScreenTrans-portable.zip" in result.stdout


def test_build_windows_script_does_not_embed_api_keys():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "OPENAI_COMPATIBLE_API_KEY" not in content
    assert "CPAMC_API_KEY" not in content
    assert "OPENAI_API_KEY" not in content
    assert "sk-" not in content


def test_build_windows_script_embeds_client_icon_assets():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "client\\app\\assets\\icons\\screentrans.ico" in content
    assert "$ClientAssets" in content
    assert "client\\app\\assets" in content
    assert "--icon" in content
    assert "--add-data" in content


def test_build_windows_script_checks_pyinstaller_exit_code():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "$LASTEXITCODE" in content
    assert "PyInstaller failed" in content


def test_build_windows_script_creates_portable_release_artifacts():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "ScreenTrans-portable" in content
    assert "ScreenTrans-portable.zip" in content
    assert "Start ScreenTrans.bat" in content
    assert "README.txt" in content
    assert "Compress-Archive" in content


def test_build_windows_script_removes_legacy_release_artifacts():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Remove-LegacyReleaseArtifacts" in content
    assert "ScreenshotTranslator" in content
    assert "ScreenshotTranslator-portable" in content
    assert "ScreenshotTranslator-portable.zip" in content


def test_build_windows_script_writes_relative_batch_launcher():
    content = SCRIPT.read_text(encoding="utf-8")

    assert 'pushd "%~dp0"' in content
    assert '-Command' in content
    assert ".\\start-packaged.ps1" in content
    assert "%~dp0start-packaged.ps1" not in content


def test_packaged_launcher_restarts_stale_screentrans_backend():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Get-BackendHealth" in content
    assert "Test-BackendMatchesLocalConfig" in content
    assert "Restart-ExistingScreenTransBackend" in content
    assert "ScreenTrans API" in content
    assert "Backend config changed" in content
    assert "Stop-Process -Id $ListenerProcessId -Force" in content
    assert "not a recognizable ScreenTrans backend" in content
    assert "openai_compatible_base_url" in content
    assert "openai_compatible_model" in content
    assert "openai_compatible_text_model" in content
    assert "openai_compatible_text_timeout_seconds" in content
    assert "openai_compatible_text_retry_enabled" in content
    assert "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS" in content
    assert "OPENAI_COMPATIBLE_TEXT_RETRY" in content


def test_portable_readme_uses_current_launcher_names():
    content = PORTABLE_README.read_text(encoding="utf-8")

    assert "Start ScreenTrans.bat" in content
    assert "ScreenTrans.exe" in content
    assert "Start Screenshot Translator.bat" not in content
    assert "ScreenshotTranslator.exe" not in content


def test_portable_readme_describes_auto_api_reload():
    content = PORTABLE_README.read_text(encoding="utf-8")

    assert "保存后后端通常会自动重新加载配置" in content
    assert "测试后端" in content
    assert "测试 API" in content
    assert "复制诊断信息" in content
    assert "清空日志" in content
    assert "系统托盘" in content
    assert "取消翻译" in content
    assert "旧的 ScreenTrans 后端配置" in content
    assert "自动重启 ScreenTrans 后端" in content
    assert "关闭软件，再重新双击 Start ScreenTrans.bat" not in content
    assert "保存并重启" not in content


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
