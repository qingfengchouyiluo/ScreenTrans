from __future__ import annotations

from pathlib import Path

from client.app import packaged_launcher


def test_packaged_launcher_invokes_start_packaged_script(tmp_path):
    script = tmp_path / "start-packaged.ps1"
    script.write_text("Write-Host 'start'", encoding="utf-8")
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_start_process(
        command: list[str],
        **kwargs: object,
    ) -> None:
        calls.append((command, kwargs))

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        powershell_path="powershell.exe",
        start_process=fake_start_process,
    )

    assert exit_code == 0
    assert calls == [
        (
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            {
                "cwd": str(tmp_path),
                "creationflags": packaged_launcher.windows_no_window_flag(),
            },
        )
    ]


def test_packaged_launcher_returns_error_when_script_is_missing(tmp_path):
    messages: list[str] = []

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        powershell_path="powershell.exe",
        start_process=lambda _command, **_kwargs: None,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "start-packaged.ps1" in messages[0]


def test_packaged_launcher_smoke_test_reports_ready(capsys):
    exit_code = packaged_launcher.run_smoke_test()

    assert exit_code == 0
    assert "launcher smoke ok" in capsys.readouterr().out
