from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build-windows.ps1"
VERIFY_SCRIPT = ROOT / "scripts" / "verify-release.ps1"
PORTABLE_README = ROOT / "docs" / "windows-portable-readme.txt"
TRIAL_GUIDE = ROOT / "docs" / "trial-guide.txt"


def test_build_windows_dry_run_reports_expected_artifacts():
    result = _run_build_windows("-DryRun")

    assert result.returncode == 0
    assert "DryRun: would build ScreenTrans.exe" in result.stdout
    assert "DryRun: would build ScreenTransBackend.exe" in result.stdout
    assert "DryRun: would build ScreenTransLauncher.exe" in result.stdout
    assert "DryRun: would write start-packaged.ps1" in result.stdout
    assert "DryRun: would write Start ScreenTrans.bat" in result.stdout
    assert "DryRun: would write diagnose.ps1" in result.stdout
    assert "DryRun: would write Run Diagnostics.bat" in result.stdout
    assert "DryRun: would write README.txt" in result.stdout
    assert "DryRun: would write TRIAL-GUIDE.txt" in result.stdout
    assert "DryRun: would write RELEASE-MANIFEST.json" in result.stdout
    assert "DryRun: would create portable package directory" in result.stdout
    assert "DryRun: would create portable zip" in result.stdout
    assert "DryRun: would write portable zip SHA256" in result.stdout
    assert "dist\\windows\\ScreenTrans" in result.stdout
    assert "dist\\windows\\ScreenTrans-portable" in result.stdout
    assert "dist\\windows\\ScreenTrans-portable.zip" in result.stdout
    assert "dist\\windows\\ScreenTrans-portable.zip.sha256" in result.stdout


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


def test_build_windows_script_uses_onedir_for_client_and_backend_speed():
    content = SCRIPT.read_text(encoding="utf-8")
    client_invocation = content[
        content.index('-Name "ScreenTrans"') : content.index(
            '-Name "ScreenTransBackend"'
        )
    ]
    backend_invocation = content[
        content.index('-Name "ScreenTransBackend"') : content.index(
            '-Name "ScreenTransLauncher"'
        )
    ]
    launcher_invocation = content[content.index('-Name "ScreenTransLauncher"') :]

    assert "-OneDir" in client_invocation
    assert "-OneDir" in backend_invocation
    assert "-OneDir" not in launcher_invocation
    assert "--onedir" in content
    assert "--onefile" in content
    assert "Move-OneDirBundle -Name \"ScreenTrans\" -Destination $ClientRuntimeDir" in content
    assert (
        "Move-OneDirBundle -Name \"ScreenTransBackend\" -Destination $BackendRuntimeDir"
        in content
    )


def test_build_windows_script_builds_backend_without_console_window():
    content = SCRIPT.read_text(encoding="utf-8")
    backend_invocation = content[
        content.index('-Name "ScreenTransBackend"') : content.index(
            '-Name "ScreenTransLauncher"'
        )
    ]

    assert "-Windowed" in backend_invocation


def test_build_windows_script_creates_portable_release_artifacts():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "ScreenTrans-portable" in content
    assert "ScreenTrans-portable.zip" in content
    assert "ScreenTrans-portable.zip.sha256" in content
    assert "ScreenTransLauncher.exe" in content
    assert "app\\ScreenTrans.exe" in content
    assert "backend\\ScreenTransBackend.exe" in content
    assert "Start ScreenTrans.bat" in content
    assert "Run Diagnostics.bat" in content
    assert "diagnose.ps1" in content
    assert "README.txt" in content
    assert "TRIAL-GUIDE.txt" in content
    assert "RELEASE-MANIFEST.json" in content
    assert "docs\\trial-guide.txt" in content
    assert "Compress-Archive" in content
    assert "Write-PortableZipHash" in content
    assert "Get-FileHash" in content


def test_build_windows_script_preserves_local_api_config_without_zipping_it():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Read-ExistingPortableLocalConfig" in content
    assert "Restore-ExistingPortableLocalConfig" in content
    assert "Restore-ExistingPortableLocalConfig -Content $ExistingLocalConfig" in content
    assert "Compress-Archive -Path $PortableDir -DestinationPath $PortableZip -Force" in content
    assert content.index(
        "Compress-Archive -Path $PortableDir -DestinationPath $PortableZip -Force"
    ) < content.index(
        "Restore-ExistingPortableLocalConfig -Content $ExistingLocalConfig"
    )


def test_build_windows_script_writes_release_version_manifest():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "from shared.version import APP_VERSION" in content
    assert "from shared.version import RELEASE_CHANNEL" in content
    assert "Write-ReleaseManifest" in content
    assert "built_at_utc" in content
    assert "sha256" in content
    assert "ScreenTransLauncher.exe" in content
    assert "app\\ScreenTrans.exe" in content
    assert "backend\\ScreenTransBackend.exe" in content


def test_build_windows_script_writes_diagnostics_entrypoints():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Write-DiagnosticsScript" in content
    assert "Write-DiagnosticsBatchLauncher" in content
    assert "ScreenTrans diagnostics" in content
    assert "launcher executable" in content
    assert "client smoke test" in content
    assert "backend smoke test" in content
    assert "running backend health" in content


def test_build_windows_script_removes_legacy_release_artifacts():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Remove-LegacyReleaseArtifacts" in content
    assert "ScreenshotTranslator" in content
    assert "ScreenshotTranslator-portable" in content
    assert "ScreenshotTranslator-portable.zip" in content


def test_build_windows_script_writes_batch_launcher_that_delegates_to_exe():
    content = SCRIPT.read_text(encoding="utf-8")

    assert 'pushd "%~dp0"' in content
    assert 'start "" "%~dp0ScreenTransLauncher.exe"' in content
    assert 'powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "& \'.\\start-packaged.ps1\'"' not in content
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


def test_packaged_launcher_starts_client_without_waiting_for_backend_ready():
    content = SCRIPT.read_text(encoding="utf-8")

    assert "Start-PackagedBackend -WaitForReady:$false" in content
    assert "AddSeconds(20)" not in content
    assert "Start-Client" in content
    assert content.index("function Start-Client") < content.index(
        "if (Test-Path $LocalConfig)"
    )
    assert content.index("Start-Client") < content.rindex(
        "Start-PackagedBackend -WaitForReady:$false"
    )


def test_portable_readme_uses_current_launcher_names():
    content = PORTABLE_README.read_text(encoding="utf-8")

    assert "ScreenTransLauncher.exe" in content
    assert "Start ScreenTrans.bat" in content
    assert "ScreenTrans.exe" in content
    assert "优先双击 ScreenTransLauncher.exe" in content
    assert "Start Screenshot Translator.bat" not in content
    assert "ScreenshotTranslator.exe" not in content


def test_portable_readme_describes_auto_api_reload():
    content = PORTABLE_README.read_text(encoding="utf-8")
    assert "Run Diagnostics.bat" in content
    assert "RELEASE-MANIFEST.json" in content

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


def test_trial_guide_is_plain_user_facing_and_secret_free():
    content = TRIAL_GUIDE.read_text(encoding="utf-8")
    assert "Run Diagnostics.bat" in content
    assert "RELEASE-MANIFEST.json" in content

    assert "ScreenTrans 试用说明" in content
    assert "ScreenTransLauncher.exe" in content
    assert "双击 Start ScreenTrans.bat" in content
    assert "F1" in content
    assert "F2" in content
    assert "F3" in content
    assert "复制诊断信息" in content
    assert "API Key" in content
    assert "sk-" not in content


def test_verify_release_dry_run_reports_expected_checks():
    result = _run_powershell_script(VERIFY_SCRIPT, "-DryRun")

    assert result.returncode == 0
    assert "DryRun: would verify portable release package" in result.stdout
    assert "launchers, README, trial guide" in result.stdout
    assert "executable smoke tests" in result.stdout


def test_verify_release_script_checks_release_manifest():
    content = VERIFY_SCRIPT.read_text(encoding="utf-8")

    assert "RELEASE-MANIFEST.json" in content
    assert "ConvertFrom-Json" in content
    assert "missing version" in content
    assert "missing sha256" in content
    assert "invalid sha256" in content
    assert "app\\\\ScreenTrans.exe" in content
    assert "backend\\\\ScreenTransBackend.exe" in content


def test_verify_release_script_checks_zip_hash_and_entries():
    content = VERIFY_SCRIPT.read_text(encoding="utf-8")

    assert "portable zip SHA256" in content
    assert "Get-FileHash" in content
    assert "System.IO.Compression.ZipFile" in content
    assert "Assert-ZipContains" in content
    assert "Assert-ZipDoesNotContain" in content
    assert "server.local.ps1" in content
    assert "ScreenTransLauncher.exe" in content
    assert "client runtime directory" in content
    assert "backend runtime directory" in content
    assert "Run Diagnostics.bat" in content


def test_verify_release_script_checks_diagnostics_entrypoints():
    content = VERIFY_SCRIPT.read_text(encoding="utf-8")

    assert "Run Diagnostics.bat" in content
    assert "diagnose.ps1" in content
    assert "client smoke test" in content
    assert "backend smoke test" in content
    assert "running backend health" in content


def test_verify_release_script_does_not_embed_api_keys():
    content = VERIFY_SCRIPT.read_text(encoding="utf-8")

    assert "OPENAI_COMPATIBLE_API_KEY" not in content
    assert "CPAMC_API_KEY" not in content
    assert "OPENAI_API_KEY" not in content
    assert "sk-" not in content


def test_verify_release_script_uses_stable_executable_smoke_invocation():
    content = VERIFY_SCRIPT.read_text(encoding="utf-8")

    assert "Invoke-ExecutableSmokeTest" in content
    assert "Start-Process" in content
    assert "-Wait" in content
    assert "-PassThru" in content
    assert "$Process.ExitCode" in content


def _run_build_windows(*args: str) -> subprocess.CompletedProcess[str]:
    return _run_powershell_script(SCRIPT, *args)


def _run_powershell_script(
    script: Path,
    *args: str,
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
        cwd=ROOT,
        check=False,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        text=True,
        timeout=30,
    )
