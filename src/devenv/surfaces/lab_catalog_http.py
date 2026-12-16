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
import os
import sys
from typing import Any

from ..core.errors import DevenvError
from ..discovery import default_catalog, get_entry
from .lab_auth import (
    LOOPBACK_HOSTS,
    auth_required,
    check_bearer,
    is_loopback_host,
    refuse_lan_without_token_message,
)

__all__ = ["LOOPBACK_HOSTS", "auth_required", "create_app", "is_loopback_host", "main"]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8790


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
        err = check_bearer(request.headers)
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
            print(refuse_lan_without_token_message(a.host), file=sys.stderr)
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
