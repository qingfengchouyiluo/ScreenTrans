from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    config = request.app.state.config
    return {
        "status": "ok",
        "app": config.app_name,
        "version": config.app_version,
        "provider": config.provider,
    }

