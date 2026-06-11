from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from server.app.config import load_config
from server.app.providers.factory import create_translation_provider
from server.app.services.translation_service import TranslationService

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, object]:
    config = request.app.state.config
    return _health_payload(config, status="ok")


@router.post("/health/reload-config")
def reload_config(request: Request) -> dict[str, object]:
    local_config_path = getattr(request.app.state, "local_config_path", None)
    try:
        config = load_config(
            local_config_path=local_config_path,
            prefer_local_config=True,
        )
        provider = create_translation_provider(config)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"重新加载本地 API 配置失败：{exc}",
        ) from exc

    request.app.state.config = config
    request.app.state.translation_provider = provider
    request.app.state.translation_service = TranslationService(provider)
    return _health_payload(config, status="reloaded")


def _health_payload(config, status: str) -> dict[str, object]:
    return {
        "status": status,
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


@router.get("/health/provider-check")
def provider_check(request: Request) -> dict[str, object]:
    config = request.app.state.config
    provider = getattr(request.app.state, "translation_provider", None)
    check_connection = getattr(provider, "check_connection", None)

    if not callable(check_connection):
        return _sanitize_provider_check_payload(
            {
                "ok": False,
                "provider": config.provider,
                "real_api": config.provider in {"openai_compatible", "cpamc"},
                "base_url": config.openai_compatible_base_url or "",
                "model": config.openai_compatible_model or "",
                "elapsed_ms": 0,
                "message": "当前 provider 不支持 API 自检。",
                "error_type": "unsupported_provider_check",
            }
        )

    try:
        payload = check_connection()
    except Exception as exc:
        payload = {
            "ok": False,
            "provider": config.provider,
            "real_api": config.provider in {"openai_compatible", "cpamc"},
            "base_url": config.openai_compatible_base_url or "",
            "model": config.openai_compatible_model or "",
            "elapsed_ms": 0,
            "message": f"API 自检失败：{exc}",
            "error_type": exc.__class__.__name__,
        }

    return _sanitize_provider_check_payload(payload)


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


def _sanitize_provider_check_payload(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict):
        return {
            "ok": False,
            "provider": "unknown",
            "real_api": False,
            "base_url": "",
            "model": "",
            "elapsed_ms": 0,
            "message": "API 自检返回格式错误。",
            "error_type": "invalid_provider_check_payload",
        }

    sanitized = {
        str(key): value
        for key, value in payload.items()
        if not _is_sensitive_key(str(key))
    }
    sanitized.setdefault("ok", False)
    sanitized.setdefault("provider", "unknown")
    sanitized.setdefault("real_api", False)
    sanitized.setdefault("base_url", "")
    sanitized.setdefault("model", "")
    sanitized.setdefault("elapsed_ms", 0)
    sanitized.setdefault("message", "")
    sanitized.setdefault("error_type", None)
    return sanitized


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower()
    return "key" in normalized or "secret" in normalized or "token" in normalized
