from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from fastapi import FastAPI

from server.app.api.health import router as health_router
from server.app.api.translate import router as translate_router
from server.app.config import ServerConfig, load_config
from server.app.providers.factory import create_translation_provider
from server.app.services.translation_service import TranslationService
from shared.local_server_config import default_local_server_config_path


def create_app(
    config: ServerConfig | None = None,
    local_config_path: Path | None = None,
) -> FastAPI:
    resolved_local_config_path = local_config_path or default_local_server_config_path()
    resolved_config = config or (
        load_config(local_config_path=local_config_path)
        if local_config_path is not None
        else load_config()
    )
    translation_provider = create_translation_provider(resolved_config)
    translation_service = TranslationService(translation_provider)

    app = FastAPI(title=resolved_config.app_name, version=resolved_config.app_version)
    app.state.config = resolved_config
    app.state.local_config_path = resolved_local_config_path
    app.state.translation_provider = translation_provider
    app.state.translation_service = translation_service
    app.include_router(health_router)
    app.include_router(translate_router)
    return app


app = create_app()


def run_smoke_test() -> int:
    config = load_config()
    create_translation_provider(config)
    print(
        f"server smoke ok: app={config.app_name}; "
        f"version={config.app_version}; provider={config.provider}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ScreenTrans API")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Load server application configuration, then exit.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface for the API server.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for the API server.",
    )
    return parser


def main() -> int:
    _ensure_standard_streams()
    args = build_parser().parse_args()
    if args.smoke_test:
        return run_smoke_test()

    import uvicorn

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=False,
    )
    return 0


def _ensure_standard_streams() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
