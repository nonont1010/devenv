"""Authenticated LAN MCP/HTTP surface (ADR 0003 option B).

Exposes the full MCP tool / ``COMMANDS`` set over HTTP with the same Bearer
and bind rules as ``devenv-lab-catalog``.

Endpoints
---------
* ``GET /api/health`` → ``{"ok": true}``
* ``GET /api/tools`` → tool name list (same as stdio MCP)
* ``POST /api/command`` → ``{name, args}`` → DevenvCommandEnvelope
* GET convenience routes: ``/api/hosts``, ``/api/targets``, ``/api/doctor``,
  ``/api/orchestrators``, ``/api/guests``

Auth
----
Required when the bind host is not loopback **or** ``DEVENV_LAB_REQUIRE_AUTH=1``.
Bearer token must match ``DEVENV_LAB_TOKEN``. LAN bind without the token is
refused at process start (exit 10).

This surface intentionally has **no** browser CORS / TrustedHost localhost lock:
callers are agents and CLI tools using Bearer auth. Streamable/SSE MCP is deferred.

Requires the ``http`` extra (``starlette`` + ``uvicorn``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from ..core.envelope import error_envelope, utc_now_iso
from ..core.errors import DevenvError
from .http_api import resolve_tool
from .lab_auth import (
    LOOPBACK_HOSTS,
    auth_required,
    check_bearer,
    is_loopback_host,
    refuse_lan_without_token_message,
)
from .mcp_server import TOOL_NAMES, call_tool, list_tools

# GET convenience routes: path -> tool (parity with loopback http_api)
_GET_ROUTES = {
    "/api/hosts": "devenv_hosts_list",
    "/api/targets": "devenv_targets_list",
    "/api/doctor": "devenv_doctor",
    "/api/orchestrators": "devenv_orchestrators_list",
    "/api/guests": "devenv_guests_list",
}

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "LOOPBACK_HOSTS",
    "auth_required",
    "create_app",
    "is_loopback_host",
    "main",
]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8791


def _invalid(command: str, message: str, path: str) -> dict:
    return error_envelope(
        command,
        DevenvError("invalid_input", message, path=path),
        started_at=utc_now_iso(),
    )


def _status(env: dict) -> int:
    err = env.get("error") or {}
    code = err.get("code")
    if code == "authz":
        return 401
    return 400 if code == "invalid_input" else 200


def create_app(
    *,
    bind_host: str = DEFAULT_HOST,
    root: Path | None = None,
    local_path: Path | None = None,
) -> Any:
    """Build the Starlette LAN MCP/HTTP app for *bind_host*."""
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

    def _paths(request: Request) -> tuple[Path | None, Path | None]:
        q = request.query_params
        r, loc = q.get("root"), q.get("local")
        return (Path(r) if r else root), (Path(loc) if loc else local_path)

    def _run(request: Request, tool: str, args: dict) -> JSONResponse:
        r, loc = _paths(request)
        env = call_tool(tool, args, root=r, local_path=loc)
        return JSONResponse(env, status_code=_status(env))

    async def health(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        return JSONResponse({"ok": True})

    async def tools(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        return JSONResponse([t["name"] for t in list_tools()])

    async def command(request: Request) -> JSONResponse:
        denied = await _gate(request)
        if denied is not None:
            return denied
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            env = _invalid("unknown", "Content-Type must be application/json", "content-type")
            return JSONResponse(env, status_code=400)
        try:
            body = json.loads(await request.body())
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(
                _invalid("unknown", "body is not valid JSON", "body"),
                status_code=400,
            )
        if not isinstance(body, dict):
            return JSONResponse(
                _invalid("unknown", "body must be an object", "body"),
                status_code=400,
            )
        name = body.get("name")
        args = body.get("args")
        tool = resolve_tool(name)
        if tool is None:
            known = ", ".join(sorted(TOOL_NAMES))
            label = name if isinstance(name, str) and name else "unknown"
            env = _invalid(label, f"unknown command: {name!r}; known: {known}", "name")
            return JSONResponse(env, status_code=400)
        if args is None:
            args = {}
        if not isinstance(args, dict):
            env = _invalid(tool, "args must be an object", "args")
            return JSONResponse(env, status_code=400)
        return _run(request, tool, args)

    def _make_get(tool: str):
        async def handler(request: Request) -> JSONResponse:
            denied = await _gate(request)
            if denied is not None:
                return denied
            return _run(request, tool, {})

        return handler

    routes: list = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/tools", tools, methods=["GET"]),
        Route("/api/command", command, methods=["POST"]),
        *[Route(p, _make_get(t), methods=["GET"]) for p, t in _GET_ROUTES.items()],
    ]
    return Starlette(routes=routes)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="devenv-lan",
        description="Authenticated LAN MCP/HTTP control plane (ADR 0003 option B)",
    )
    p.add_argument("--host", default=DEFAULT_HOST, help="bind address (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--root", type=Path, default=None, help="repo root passed to dispatch")
    p.add_argument("--local", type=Path, default=None, help="local overlay YAML passed to dispatch")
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
            "devenv-lan requires the http extra: uv sync --extra http",
            file=sys.stderr,
        )
        return 2

    uvicorn.run(
        create_app(bind_host=a.host, root=a.root, local_path=a.local),
        host=a.host,
        port=a.port,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
