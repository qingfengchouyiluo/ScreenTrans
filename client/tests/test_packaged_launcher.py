from __future__ import annotations

from shared.local_server_config import LocalServerConfig, save_local_server_config

from client.app import packaged_launcher


def test_packaged_launcher_runs_startup_without_shelling_batch(tmp_path):
    launched: list[object] = []

    def fake_startup_runner(package_root: object) -> None:
        launched.append(package_root)

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        startup_runner=fake_startup_runner,
    )

    assert exit_code == 0
    assert launched == [tmp_path]


def test_packaged_launcher_reports_startup_failure(tmp_path):
    messages: list[str] = []

    def fake_startup_runner(_package_root: object) -> None:
        raise PermissionError("access denied")

    exit_code = packaged_launcher.launch_packaged_app(
        package_root=tmp_path,
        startup_runner=fake_startup_runner,
        message_sink=messages.append,
    )

    assert exit_code == 1
    assert "无法启动 ScreenTrans" in messages[0]
    assert "access denied" in messages[0]


def test_packaged_startup_starts_client_and_backend_when_port_is_closed(
    monkeypatch,
    tmp_path,
):
    client = tmp_path / "app" / "ScreenTrans.exe"
    backend = tmp_path / "backend" / "ScreenTransBackend.exe"
    client.parent.mkdir()
    backend.parent.mkdir()
    client.write_text("", encoding="utf-8")
    backend.write_text("", encoding="utf-8")
    events: list[tuple[str, object]] = []

    monkeypatch.setattr(packaged_launcher, "_is_tcp_port_open", lambda _host, _port: False)
    monkeypatch.setattr(
        packaged_launcher,
        "_start_client",
        lambda path, root: events.append(("client", (path, root))),
    )
    monkeypatch.setattr(
        packaged_launcher,
        "_start_backend",
        lambda path, root, environment: events.append(("backend", (path, root, environment))),
    )

    packaged_launcher.run_packaged_startup(tmp_path)

    assert events[0] == ("client", (client, tmp_path))
    assert events[1][0] == "backend"
    assert events[1][1][0:2] == (backend, tmp_path)
    assert events[1][1][2]["TRANSLATION_PROVIDER"] == "mock"


def test_packaged_startup_restarts_mismatched_screentrans_backend(
    monkeypatch,
    tmp_path,
):
    client = tmp_path / "app" / "ScreenTrans.exe"
    backend = tmp_path / "backend" / "ScreenTransBackend.exe"
    client.parent.mkdir()
    backend.parent.mkdir()
    client.write_text("", encoding="utf-8")
    backend.write_text("", encoding="utf-8")
    events: list[str] = []

    save_local_server_config(
        tmp_path / "scripts" / "server.local.ps1",
        LocalServerConfig(provider="openai_compatible", base_url="http://new.local/v1"),
    )
    monkeypatch.setattr(packaged_launcher, "_is_tcp_port_open", lambda _host, _port: True)
    monkeypatch.setattr(
        packaged_launcher,
        "_get_backend_health",
        lambda: {
            "app": "ScreenTrans API",
            "provider": "mock",
        },
    )
    monkeypatch.setattr(
        packaged_launcher,
        "_start_client",
        lambda _path, _root: events.append("client"),
    )
    monkeypatch.setattr(
        packaged_launcher,
        "_restart_existing_screentrans_backend",
        lambda _health: events.append("restart") or True,
    )
    monkeypatch.setattr(
        packaged_launcher,
        "_start_backend",
        lambda _path, _root, _environment: events.append("backend"),
    )

    packaged_launcher.run_packaged_startup(tmp_path)

    assert events == ["client", "restart", "backend"]


def test_local_config_is_applied_to_backend_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_TEXT_RETRY", raising=False)
    save_local_server_config(
        tmp_path / "scripts" / "server.local.ps1",
        LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="local-key",
            model="vision-model",
            text_model="text-model",
            text_timeout_seconds=12.5,
            text_retry_enabled=True,
        ),
    )

    config, environment = packaged_launcher._load_local_server_config_and_environment(tmp_path)

    assert config.provider == "openai_compatible"
    assert environment["TRANSLATION_PROVIDER"] == "openai_compatible"
    assert environment["OPENAI_COMPATIBLE_BASE_URL"] == "http://127.0.0.1:8317/v1"
    assert environment["OPENAI_COMPATIBLE_API_KEY"] == "local-key"
    assert environment["OPENAI_COMPATIBLE_MODEL"] == "vision-model"
    assert environment["OPENAI_COMPATIBLE_TEXT_MODEL"] == "text-model"
    assert environment["OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS"] == "12.5"
    assert environment["OPENAI_COMPATIBLE_TEXT_RETRY"] == "true"
    assert "TRANSLATION_PROVIDER" not in packaged_launcher.os.environ


def test_client_and_backend_start_detached(monkeypatch, tmp_path):
    client = tmp_path / "app" / "ScreenTrans.exe"
    backend = tmp_path / "backend" / "ScreenTransBackend.exe"
    launches: list[tuple[list[str], dict[str, object]]] = []

    def fake_popen(args: list[str], **kwargs: object) -> object:
        launches.append((args, kwargs))
        return object()

    monkeypatch.setattr(packaged_launcher.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(packaged_launcher, "windows_detached_process_flags", lambda: 8)
    monkeypatch.setattr(packaged_launcher, "windows_detached_no_window_flags", lambda: 16)

    packaged_launcher._start_client(client, tmp_path)
    packaged_launcher._start_backend(backend, tmp_path, {"TRANSLATION_PROVIDER": "mock"})

    assert launches[0][0] == [str(client)]
    assert launches[0][1]["cwd"] == str(client.parent)
    assert launches[0][1]["creationflags"] == 8
    assert launches[0][1]["stdin"] is packaged_launcher.subprocess.DEVNULL
    assert launches[0][1]["stdout"] is packaged_launcher.subprocess.DEVNULL
    assert launches[0][1]["stderr"] is packaged_launcher.subprocess.DEVNULL
    assert launches[0][1]["close_fds"] is True
    assert launches[1][0] == [
        str(backend),
        "--host",
        packaged_launcher.BACKEND_HOST,
        "--port",
        str(packaged_launcher.BACKEND_PORT),
    ]
    assert launches[1][1]["cwd"] == str(backend.parent)
    assert launches[1][1]["creationflags"] == 16
    assert launches[1][1]["stdin"] is packaged_launcher.subprocess.DEVNULL
    assert launches[1][1]["stdout"] is packaged_launcher.subprocess.DEVNULL
    assert launches[1][1]["stderr"] is packaged_launcher.subprocess.DEVNULL
    assert launches[1][1]["close_fds"] is True
    assert launches[1][1]["env"] == {"TRANSLATION_PROVIDER": "mock"}


def test_backend_health_matches_openai_compatible_config():
    config = LocalServerConfig(
        provider="openai_compatible",
        base_url="http://127.0.0.1:8317/v1",
        model="vision-model",
        text_model="text-model",
        text_timeout_seconds=12.5,
        text_retry_enabled=True,
    )

    assert packaged_launcher._backend_matches_local_config(
        {
            "app": "ScreenTrans API",
            "provider": "openai_compatible",
            "openai_compatible_base_url": "http://127.0.0.1:8317/v1",
            "openai_compatible_model": "vision-model",
            "openai_compatible_text_model": "text-model",
            "openai_compatible_text_timeout_seconds": 12.5,
            "openai_compatible_text_retry_enabled": True,
        },
        config,
    )


def test_packaged_executable_resolution_prefers_runtime_bundles(tmp_path):
    legacy = tmp_path / "ScreenTrans.exe"
    bundled = tmp_path / "app" / "ScreenTrans.exe"
    legacy.write_text("", encoding="utf-8")
    bundled.parent.mkdir()
    bundled.write_text("", encoding="utf-8")

    resolved = packaged_launcher._resolve_packaged_executable(
        tmp_path,
        packaged_launcher.CLIENT_BUNDLE_EXE,
        "ScreenTrans.exe",
    )

    assert resolved == bundled


def test_packaged_executable_resolution_keeps_legacy_fallback(tmp_path):
    legacy = tmp_path / "ScreenTrans.exe"
    legacy.write_text("", encoding="utf-8")

    resolved = packaged_launcher._resolve_packaged_executable(
        tmp_path,
        packaged_launcher.CLIENT_BUNDLE_EXE,
        "ScreenTrans.exe",
    )

    assert resolved == legacy


def test_packaged_launcher_smoke_test_reports_ready(capsys):
    exit_code = packaged_launcher.run_smoke_test()

    assert exit_code == 0
    assert "launcher smoke ok" in capsys.readouterr().out
