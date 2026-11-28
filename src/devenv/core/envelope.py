"""Command envelope helpers (contracts/envelope.schema.json)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .errors import ERROR_CODES, DevenvError

__all__ = ["ERROR_CODES", "ok_envelope", "error_envelope", "validate_envelope", "utc_now_iso"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def ok_envelope(
    command: str,
    data: Any = None,
    *,
    host: str = "local",
    started_at: str | None = None,
    finished_at: str | None = None,
    warnings: list[str] | None = None,
) -> dict:
    started = started_at or utc_now_iso()
    env: dict = {
        "ok": True,
        "command": command,
        "host": host,
        "started_at": started,
        "finished_at": finished_at or utc_now_iso(),
        "exit_code": 0,
        "warnings": list(warnings or []),
    }
    if data is not None:
        env["data"] = data
    return env


def error_envelope(
    command: str,
    error: DevenvError,
    *,
    host: str = "local",
    started_at: str | None = None,
    finished_at: str | None = None,
    warnings: list[str] | None = None,
    data: Any = None,
) -> dict:
    env: dict = {
        "ok": False,
        "command": command,
        "host": host,
        "started_at": started_at or utc_now_iso(),
        "finished_at": finished_at or utc_now_iso(),
        "exit_code": error.exit_code,
        "warnings": list(warnings or []),
        "error": error.to_dict(),
    }
    if data is not None:
        env["data"] = data
    return env


def validate_envelope(env: Any) -> None:
    """Raise DevenvError(invalid_input) if *env* violates envelope.schema.json."""
    from .schema import validate

    validate(env, "envelope")
