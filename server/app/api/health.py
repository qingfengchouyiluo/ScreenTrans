from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, object]:
    config = request.app.state.config
    return {
        "status": "ok",
        "app": config.app_name,
        "version": config.app_version,
        "provider": config.provider,
        "real_api": config.provider in {"openai_compatible", "cpamc"},
        "provider_configured": _is_provider_configured(config),
        "openai_compatible_base_url": config.openai_compatible_base_url or "",
        "openai_compatible_model": config.openai_compatible_model or "",
        "openai_compatible_text_model": config.openai_compatible_text_model or "",
        "openai_compatible_effective_text_model": (
            config.openai_compatible_text_model or config.openai_compatible_model or ""
        ),
        "openai_compatible_text_timeout_seconds": (
            config.openai_compatible_text_timeout_seconds
        ),
        "openai_compatible_text_retry_enabled": (
            config.openai_compatible_text_retry_enabled
        ),
    }


def _is_provider_configured(config) -> bool:
    if config.provider == "mock":
        return True

    if config.provider not in {"openai_compatible", "cpamc"}:
        return False

    return all(
        [
            config.openai_compatible_base_url,
            config.openai_compatible_api_key,
            config.openai_compatible_model,
        ]
    )
