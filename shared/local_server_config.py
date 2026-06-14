from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path


_ENV_ASSIGNMENT_START_PATTERN = re.compile(
    r"^\s*\$env:([A-Za-z_][A-Za-z0-9_]*)\s*=\s*'(.*)$"
)


@dataclass(frozen=True)
class LocalServerConfig:
    provider: str = "mock"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    text_model: str = ""
    text_timeout_seconds: float = 30.0
    text_retry_enabled: bool = False


def default_local_server_config_path() -> Path:
    if getattr(sys, "frozen", False):
        return _migrated_user_local_server_config_path()

    return Path(__file__).resolve().parents[1] / "scripts" / "server.local.ps1"


def user_local_server_config_path() -> Path:
    app_data = os.getenv("APPDATA")
    if app_data:
        return Path(app_data) / "ScreenTrans" / "server.local.ps1"

    return Path.home() / ".screentrans" / "server.local.ps1"


def legacy_portable_local_server_config_path() -> Path:
    return Path(sys.executable).resolve().parent / "scripts" / "server.local.ps1"


def _migrated_user_local_server_config_path() -> Path:
    target = user_local_server_config_path()
    if target.exists():
        return target

    legacy = legacy_portable_local_server_config_path()
    if legacy.exists():
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(legacy.read_bytes())
        except OSError:
            return legacy

    return target


def load_local_server_config(path: Path) -> LocalServerConfig:
    if not path.exists():
        return LocalServerConfig()

    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return LocalServerConfig()

    env = _parse_powershell_env_assignments(lines)
    base_url = _first_non_empty(
        env,
        "OPENAI_COMPATIBLE_BASE_URL",
        "CPAMC_BASE_URL",
        "OPENAI_BASE_URL",
    )
    api_key = _first_non_empty(
        env,
        "OPENAI_COMPATIBLE_API_KEY",
        "CPAMC_API_KEY",
        "OPENAI_API_KEY",
    )
    model = _first_non_empty(
        env,
        "OPENAI_COMPATIBLE_MODEL",
        "CPAMC_MODEL",
        "OPENAI_MODEL",
    )
    return LocalServerConfig(
        provider=_resolve_provider(
            _first_non_empty(
                env,
                "TRANSLATION_PROVIDER",
                "SCREENSHOT_TRANSLATOR_PROVIDER",
            ),
            base_url=base_url,
            api_key=api_key,
            model=model,
        ),
        base_url=base_url,
        api_key=api_key,
        model=model,
        text_model=_first_non_empty(
            env,
            "OPENAI_COMPATIBLE_TEXT_MODEL",
            "CPAMC_TEXT_MODEL",
            "OPENAI_TEXT_MODEL",
        ),
        text_timeout_seconds=_float_from_env(
            env,
            "OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS",
            fallback=30.0,
        ),
        text_retry_enabled=_bool_from_env(
            env,
            "OPENAI_COMPATIBLE_TEXT_RETRY",
            fallback=False,
        ),
    )


def save_local_server_config(path: Path, config: LocalServerConfig) -> None:
    base_url = config.base_url.strip()
    api_key = config.api_key.strip()
    model = config.model.strip()
    provider = _resolve_provider(
        config.provider,
        base_url=base_url,
        api_key=api_key,
        model=model,
    )
    lines = [
        f"$env:TRANSLATION_PROVIDER = '{_escape_powershell_value(provider)}'",
        (
            "$env:OPENAI_COMPATIBLE_BASE_URL = "
            f"'{_escape_powershell_value(base_url)}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_API_KEY = "
            f"'{_escape_powershell_value(api_key)}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_MODEL = "
            f"'{_escape_powershell_value(model)}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_TEXT_MODEL = "
            f"'{_escape_powershell_value(config.text_model.strip())}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_TEXT_TIMEOUT_SECONDS = "
            f"'{_escape_powershell_value(_format_seconds(config.text_timeout_seconds))}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_TEXT_RETRY = "
            f"'{_escape_powershell_value(_format_bool(config.text_retry_enabled))}'"
        ),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _parse_powershell_env_assignments(lines: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        match = _ENV_ASSIGNMENT_START_PATTERN.match(line)
        if match is None:
            index += 1
            continue

        name = match.group(1)
        first_value_part = match.group(2)
        if first_value_part.endswith("'"):
            values[name] = first_value_part[:-1].replace("''", "'")
            index += 1
            continue

        value_lines = [first_value_part]
        index += 1
        while index < len(lines):
            current_line = lines[index]
            if current_line.endswith("'"):
                value_lines.append(current_line[:-1])
                index += 1
                break

            value_lines.append(current_line)
            index += 1

        values[name] = "\n".join(value_lines).replace("''", "'")

    return values


def _first_non_empty(values: dict[str, str], *names: str) -> str:
    for name in names:
        value = values.get(name)
        if value is not None and value.strip():
            return value.strip()
    return ""


def _normalize_provider(provider: str) -> str:
    normalized = provider.strip().lower()
    return normalized or "mock"


def _resolve_provider(
    provider: str,
    *,
    base_url: str,
    api_key: str,
    model: str,
) -> str:
    normalized = _normalize_provider(provider)
    if normalized == "mock" and base_url.strip() and api_key.strip() and model.strip():
        return "openai_compatible"

    return normalized


def _float_from_env(
    values: dict[str, str],
    name: str,
    *,
    fallback: float,
) -> float:
    value = values.get(name)
    if value is None or not value.strip():
        return fallback

    try:
        parsed = float(value.strip())
    except ValueError:
        return fallback

    return max(1.0, parsed)


def _bool_from_env(
    values: dict[str, str],
    name: str,
    *,
    fallback: bool,
) -> bool:
    value = values.get(name)
    if value is None or not value.strip():
        return fallback

    return value.strip().lower() in {"1", "true", "yes", "on"}


def _format_seconds(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(value)


def _format_bool(value: bool) -> str:
    return "true" if value else "false"


def _escape_powershell_value(value: str) -> str:
    return value.replace("'", "''")
