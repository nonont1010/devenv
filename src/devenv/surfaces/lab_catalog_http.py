"""Lab discovery HTTP surface (ADR 0003).

Endpoints
---------
* ``GET /lab/health`` → ``{"ok": true}``
* ``GET /lab/catalog`` → ``CatalogSnapshot.to_dict()``
* ``GET /lab/catalog/{id}`` → entry dict or 404 envelope

Auth
----
Required when the bind host is not loopback **or** ``DEVENV_LAB_REQUIRE_AUTH=1``.
Bearer token must match ``DEVENV_LAB_TOKEN`` (``hmac.compare_digest``). Missing or
wrong credentials return HTTP 401 with ``{ok:false,error:{code:authz,...}}``.

LAN bind without ``DEVENV_LAB_TOKEN`` is refused at process start (exit 10).

Requires the ``http`` extra (``starlette`` + ``uvicorn``).
"""

from __future__ import annotations

import argparse
import hmac
import os
import sys
from typing import Any

from ..core.errors import DevenvError
from ..discovery import default_catalog, get_entry

__all__ = ["LOOPBACK_HOSTS", "auth_required", "create_app", "is_loopback_host", "main"]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8790
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_loopback_host(host: str) -> bool:
    return host in LOOPBACK_HOSTS


def auth_required(bind_host: str) -> bool:
    if not is_loopback_host(bind_host):
        return True
    return os.environ.get("DEVENV_LAB_REQUIRE_AUTH") == "1"


def _auth_error(message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": {"code": "authz", "message": message, "retryable": False},
    }


def _not_found(message: str, *, path: str = "id") -> dict[str, Any]:
    return {
        "ok": False,
        "error": {
            "code": "invalid_input",
            "message": message,
            "path": path,
            "retryable": False,
        },
    }


def _check_bearer(request_headers: Any) -> dict[str, Any] | None:
    """Return an auth error body if the request fails the Bearer gate; else None."""
    expected = os.environ.get("DEVENV_LAB_TOKEN", "")
    if not expected:
        return _auth_error("authentication required: DEVENV_LAB_TOKEN is unset")
    header = request_headers.get("authorization") or request_headers.get("Authorization")
    if not isinstance(header, str) or not header:
        return _auth_error("authentication required: missing Authorization Bearer token")
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return _auth_error("authentication required: expected Authorization: Bearer <token>")
    supplied = parts[1]
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        return _auth_error("authentication failed")
    return None


def create_app(*, bind_host: str = DEFAULT_HOST, base_url: str | None = None) -> Any:
    """Build the Starlette lab-catalog app for *bind_host*."""
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    require = auth_required(bind_host)

    async def _gate(request: Request) -> JSONResponse | None:
        if not require:
            return None
        err = _check_bearer(request.headers)
        if err is not None:
            return JSONResponse(err, status_code=401)
        return None

    async def health(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        return JSONResponse({"ok": True})

    async def catalog(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        snap = default_catalog(base_url=base_url)
        return JSONResponse(snap.to_dict())

    async def catalog_entry(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        entry_id = request.path_params.get("id", "")
        try:
            entry = get_entry(entry_id, base_url=base_url)
        except DevenvError as exc:
            return JSONResponse(_not_found(exc.message, path=exc.path or "id"), status_code=404)
        return JSONResponse(entry.to_dict())

    routes = [
        Route("/lab/health", health, methods=["GET"]),
        Route("/lab/catalog", catalog, methods=["GET"]),
        Route("/lab/catalog/{id:path}", catalog_entry, methods=["GET"]),
    ]
    return Starlette(routes=routes)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="devenv-lab-catalog",
        description="Lab discovery catalog HTTP server (ADR 0003)",
    )
    p.add_argument("--host", default=DEFAULT_HOST, help="bind address (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument(
        "--base-url",
        default=None,
        help="optional public HTTP base for catalog connection hints (no trailing slash)",
    )
    a = p.parse_args(argv)

    if not is_loopback_host(a.host):
        token = os.environ.get("DEVENV_LAB_TOKEN", "")
        if not token:
            print(
                "refusing to bind non-loopback host without DEVENV_LAB_TOKEN "
                f"(host={a.host!r}); set the env var or bind 127.0.0.1/localhost/::1",
                file=sys.stderr,
            )
            return 10

    try:
        import uvicorn
    except ImportError:
        print(
            "devenv-lab-catalog requires the http extra: uv sync --extra http",
            file=sys.stderr,
        )
        return 2

    uvicorn.run(create_app(bind_host=a.host, base_url=a.base_url), host=a.host, port=a.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
