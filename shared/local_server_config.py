from __future__ import annotations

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


def default_local_server_config_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "scripts" / "server.local.ps1"

    return Path(__file__).resolve().parents[1] / "scripts" / "server.local.ps1"


def load_local_server_config(path: Path) -> LocalServerConfig:
    if not path.exists():
        return LocalServerConfig()

    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return LocalServerConfig()

    env = _parse_powershell_env_assignments(lines)
    return LocalServerConfig(
        provider=_normalize_provider(
            _first_non_empty(
                env,
                "TRANSLATION_PROVIDER",
                "SCREENSHOT_TRANSLATOR_PROVIDER",
            )
        ),
        base_url=_first_non_empty(
            env,
            "OPENAI_COMPATIBLE_BASE_URL",
            "CPAMC_BASE_URL",
            "OPENAI_BASE_URL",
        ),
        api_key=_first_non_empty(
            env,
            "OPENAI_COMPATIBLE_API_KEY",
            "CPAMC_API_KEY",
            "OPENAI_API_KEY",
        ),
        model=_first_non_empty(
            env,
            "OPENAI_COMPATIBLE_MODEL",
            "CPAMC_MODEL",
            "OPENAI_MODEL",
        ),
        text_model=_first_non_empty(
            env,
            "OPENAI_COMPATIBLE_TEXT_MODEL",
            "CPAMC_TEXT_MODEL",
            "OPENAI_TEXT_MODEL",
        ),
    )


def save_local_server_config(path: Path, config: LocalServerConfig) -> None:
    provider = _normalize_provider(config.provider)
    lines = [
        f"$env:TRANSLATION_PROVIDER = '{_escape_powershell_value(provider)}'",
        (
            "$env:OPENAI_COMPATIBLE_BASE_URL = "
            f"'{_escape_powershell_value(config.base_url.strip())}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_API_KEY = "
            f"'{_escape_powershell_value(config.api_key.strip())}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_MODEL = "
            f"'{_escape_powershell_value(config.model.strip())}'"
        ),
        (
            "$env:OPENAI_COMPATIBLE_TEXT_MODEL = "
            f"'{_escape_powershell_value(config.text_model.strip())}'"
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


def _escape_powershell_value(value: str) -> str:
    return value.replace("'", "''")
