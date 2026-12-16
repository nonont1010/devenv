"""Shared lab surface auth (ADR 0003 catalog + option B LAN MCP/HTTP).

Rules
-----
* Loopback may stay token-optional for local DX.
* Off-loopback bind requires ``DEVENV_LAB_TOKEN`` at process start.
* When auth is required, Bearer must match ``DEVENV_LAB_TOKEN`` via
  ``hmac.compare_digest``. Force auth on loopback with ``DEVENV_LAB_REQUIRE_AUTH=1``.
"""

from __future__ import annotations

import hmac
import os
from typing import Any, Mapping

__all__ = [
    "LOOPBACK_HOSTS",
    "auth_error_body",
    "auth_required",
    "check_bearer",
    "is_loopback_host",
    "refuse_lan_without_token_message",
]

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_loopback_host(host: str) -> bool:
    return host in LOOPBACK_HOSTS


def auth_required(bind_host: str) -> bool:
    if not is_loopback_host(bind_host):
        return True
    return os.environ.get("DEVENV_LAB_REQUIRE_AUTH") == "1"


def auth_error_body(message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": {"code": "authz", "message": message, "retryable": False},
    }


def check_bearer(request_headers: Mapping[str, Any] | Any) -> dict[str, Any] | None:
    """Return an auth error body if the request fails the Bearer gate; else None."""
    expected = os.environ.get("DEVENV_LAB_TOKEN", "")
    if not expected:
        return auth_error_body("authentication required: DEVENV_LAB_TOKEN is unset")
    get = request_headers.get
    header = get("authorization") or get("Authorization")
    if not isinstance(header, str) or not header:
        return auth_error_body("authentication required: missing Authorization Bearer token")
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return auth_error_body("authentication required: expected Authorization: Bearer <token>")
    supplied = parts[1]
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        return auth_error_body("authentication failed")
    return None


def refuse_lan_without_token_message(host: str) -> str:
    return (
        "refusing to bind non-loopback host without DEVENV_LAB_TOKEN "
        f"(host={host!r}); set the env var or bind 127.0.0.1/localhost/::1"
    )
