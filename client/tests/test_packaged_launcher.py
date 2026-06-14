from __future__ import annotations

from client.app import packaged_launcher


def test_packaged_launcher_runs_packaged_script_without_shelling_batch(tmp_path):
    script = tmp_path / "start-packaged.ps1"
    batch = tmp_path / "Start ScreenTrans.bat"
    script.write_text("Write-Host 'start'", encoding="utf-8")
    batch.write_text("@echo off", encoding="utf-8")
    launched: list[tuple[object, object]] = []

    def fake_powershell_runner(
        script_path: object,
        working_directory: object,
    ) -> None:
        launched.append((script_path, working_directory))

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        powershell_runner=fake_powershell_runner,
    )

    assert exit_code == 0
    assert launched == [(script, tmp_path)]


def test_packaged_launcher_returns_error_when_packaged_script_is_missing(tmp_path):
    messages: list[str] = []

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        powershell_runner=lambda _script_path, _working_directory: None,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "start-packaged.ps1" in messages[0]


def test_packaged_launcher_reports_hidden_powershell_failure(tmp_path):
    script = tmp_path / "start-packaged.ps1"
    script.write_text("Write-Host 'start'", encoding="utf-8")
    messages: list[str] = []

    def fake_powershell_runner(_script_path: object, _working_directory: object) -> None:
        raise PermissionError("access denied")

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        powershell_runner=fake_powershell_runner,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "无法启动 ScreenTrans" in messages[0]
    assert "access denied" in messages[0]


def test_hidden_powershell_runner_uses_no_window_flag(monkeypatch, tmp_path):
    script = tmp_path / "start-packaged.ps1"
    script.write_text("Write-Host 'start'", encoding="utf-8")
    launched: dict[str, object] = {}

    def fake_popen(args: object, **kwargs: object) -> object:
        launched["args"] = args
        launched["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(packaged_launcher.sys, "platform", "win32")
    monkeypatch.setattr(packaged_launcher.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(packaged_launcher.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(packaged_launcher, "_windows_powershell_exe", lambda: "powershell.exe")

    packaged_launcher.run_powershell_script_hidden(script, tmp_path)

    assert launched["args"] == [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    ]
    assert launched["kwargs"] == {
        "cwd": str(tmp_path),
        "creationflags": 0x08000000,
    }


def test_packaged_launcher_smoke_test_reports_ready(capsys):
    exit_code = packaged_launcher.run_smoke_test()

    assert exit_code == 0
    assert "launcher smoke ok" in capsys.readouterr().out
