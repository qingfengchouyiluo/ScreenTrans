from __future__ import annotations

from client.app import packaged_launcher


def test_packaged_launcher_opens_batch_launcher_through_shell(tmp_path):
    script = tmp_path / "start-packaged.ps1"
    batch = tmp_path / "Start ScreenTrans.bat"
    script.write_text("Write-Host 'start'", encoding="utf-8")
    batch.write_text("@echo off", encoding="utf-8")
    opened: list[tuple[object, object]] = []

    def fake_shell_open(
        file_path: object,
        working_directory: object,
    ) -> None:
        opened.append((file_path, working_directory))

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        shell_open=fake_shell_open,
    )

    assert exit_code == 0
    assert opened == [(batch, tmp_path)]


def test_packaged_launcher_returns_error_when_batch_launcher_is_missing(tmp_path):
    messages: list[str] = []

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        shell_open=lambda _file_path, _working_directory: None,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "Start ScreenTrans.bat" in messages[0]


def test_packaged_launcher_reports_shell_open_failure(tmp_path):
    batch = tmp_path / "Start ScreenTrans.bat"
    batch.write_text("@echo off", encoding="utf-8")
    messages: list[str] = []

    def fake_shell_open(_file_path: object, _working_directory: object) -> None:
        raise PermissionError("access denied")

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        shell_open=fake_shell_open,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "无法启动 ScreenTrans" in messages[0]
    assert "access denied" in messages[0]


def test_packaged_launcher_smoke_test_reports_ready(capsys):
    exit_code = packaged_launcher.run_smoke_test()

    assert exit_code == 0
    assert "launcher smoke ok" in capsys.readouterr().out
