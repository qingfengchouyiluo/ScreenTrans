from __future__ import annotations

import sys

from server.app.main import _ensure_standard_streams, build_parser


def test_server_parser_accepts_host_and_port():
    args = build_parser().parse_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
        ]
    )

    assert args.host == "127.0.0.1"
    assert args.port == 8765


def test_server_main_restores_missing_standard_streams(monkeypatch):
    original_stdout = sys.stdout
    original_stderr = sys.stderr
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    try:
        _ensure_standard_streams()

        assert sys.stdout is not None
        assert sys.stderr is not None
    finally:
        sys.stdout.close()
        sys.stderr.close()
        monkeypatch.setattr(sys, "stdout", original_stdout)
        monkeypatch.setattr(sys, "stderr", original_stderr)
