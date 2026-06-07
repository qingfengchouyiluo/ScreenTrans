from __future__ import annotations

from server.app.main import build_parser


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
