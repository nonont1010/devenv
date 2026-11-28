"""HTTP surface: thin local-only Starlette adapter over the MCP tool registry / ``dispatch``.

Every command endpoint returns the same envelope JSON as CLI ``--json`` and MCP.

Security
--------
* ``main()`` binds 127.0.0.1 by default; there is no authentication, so do not expose it.
* ``TrustedHostMiddleware`` only accepts localhost ``Host`` headers (DNS-rebinding guard).
* CORS allows only ``http(s)://localhost|127.0.0.1|[::1]`` origins.
* ``POST /api/command`` requires ``Content-Type: application/json`` (forces a CORS preflight).
* Literal ``token``/``password`` values are rejected by core dispatch (``authz`` envelope).

Requires the ``http`` extra (``starlette`` + ``uvicorn``).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ..core.envelope import error_envelope, utc_now_iso
from ..core.errors import DevenvError
from .mcp_server import _TOOLS, TOOL_NAMES, call_tool, list_tools

__all__ = ["create_app", "main", "resolve_tool"]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8787
_REPO_ROOT = Path(__file__).resolve().parents[3]
_LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]", "::1", "testserver"]
_LOCAL_ORIGIN_RE = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"

_COMMAND_TO_TOOL = {cmd: tool for tool, (cmd, _d, _s) in _TOOLS.items()}

# GET convenience routes: path -> tool
_GET_ROUTES = {
    "/api/hosts": "devenv_hosts_list",
    "/api/targets": "devenv_targets_list",
    "/api/doctor": "devenv_doctor",
    "/api/orchestrators": "devenv_orchestrators_list",
    "/api/guests": "devenv_guests_list",
}

_LANDING = """<!doctype html>
<html><head><meta charset="utf-8"><title>devenv</title></head>
<body><h1>devenv HTTP API</h1>
<p>The web UI is not built. Build it with <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>
(output expected in <code>web/dist</code>), then restart <code>devenv-serve</code>.</p>
<p>API: <a href="/api/health">/api/health</a>, <a href="/api/tools">/api/tools</a>,
POST <code>/api/command</code>.</p></body></html>
"""


def resolve_tool(name: Any) -> str | None:
    """Map ``hosts.list`` or ``devenv_hosts_list`` to the MCP tool name (None if unknown)."""
    if not isinstance(name, str):
        return None
    if name in TOOL_NAMES:
        return name
    return _COMMAND_TO_TOOL.get(name)


def _invalid(command: str, message: str, path: str) -> dict:
    return error_envelope(command, DevenvError("invalid_input", message, path=path),
                          started_at=utc_now_iso())


def _status(env: dict) -> int:
    err = env.get("error") or {}
    return 400 if err.get("code") == "invalid_input" else 200


def create_app(root: Path | None = None, local_path: Path | None = None) -> Any:
    """Build the Starlette app. *root*/*local_path* are defaults; query params override."""
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.middleware.cors import CORSMiddleware
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from starlette.requests import Request
    from starlette.responses import HTMLResponse, JSONResponse
    from starlette.routing import Mount, Route
    from starlette.staticfiles import StaticFiles

    def _paths(request: Request) -> tuple[Path | None, Path | None]:
        q = request.query_params
        r, loc = q.get("root"), q.get("local")
        return (Path(r) if r else root), (Path(loc) if loc else local_path)

    def _run(request: Request, tool: str, args: dict) -> JSONResponse:
        r, loc = _paths(request)
        env = call_tool(tool, args, root=r, local_path=loc)
        return JSONResponse(env, status_code=_status(env))

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    async def tools(_request: Request) -> JSONResponse:
        return JSONResponse([t["name"] for t in list_tools()])

    async def command(request: Request) -> JSONResponse:
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            env = _invalid("unknown", "Content-Type must be application/json", "content-type")
            return JSONResponse(env, status_code=400)
        try:
            body = json.loads(await request.body())
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(_invalid("unknown", "body is not valid JSON", "body"), status_code=400)
        if not isinstance(body, dict):
            return JSONResponse(_invalid("unknown", "body must be an object", "body"), status_code=400)
        name = body.get("name")
        args = body.get("args")
        tool = resolve_tool(name)
        if tool is None:
            known = ", ".join(sorted(_COMMAND_TO_TOOL))
            label = name if isinstance(name, str) and name else "unknown"
            env = _invalid(label, f"unknown command: {name!r}; known: {known}", "name")
            return JSONResponse(env, status_code=400)
        if args is None:
            args = {}
        if not isinstance(args, dict):
            env = _invalid(_TOOLS[tool][0], "args must be an object", "args")
            return JSONResponse(env, status_code=400)
        return _run(request, tool, args)

    def _make_get(tool: str):
        async def handler(request: Request) -> JSONResponse:
            return _run(request, tool, {})
        return handler

    async def landing(_request: Request) -> HTMLResponse:
        return HTMLResponse(_LANDING)

    routes: list = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/tools", tools, methods=["GET"]),
        Route("/api/command", command, methods=["POST"]),
        *[Route(p, _make_get(t), methods=["GET"]) for p, t in _GET_ROUTES.items()],
    ]
    dist = _REPO_ROOT / "web" / "dist"
    if dist.is_dir():
        routes.append(Mount("/", app=StaticFiles(directory=str(dist), html=True), name="spa"))
    else:
        routes.append(Route("/", landing, methods=["GET"]))

    middleware = [
        Middleware(TrustedHostMiddleware, allowed_hosts=_LOCAL_HOSTS),
        Middleware(CORSMiddleware, allow_origins=[], allow_origin_regex=_LOCAL_ORIGIN_RE,
                   allow_methods=["GET", "POST"], allow_headers=["content-type"]),
    ]
    return Starlette(routes=routes, middleware=middleware)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="devenv-serve", description="Local-only devenv HTTP API")
    p.add_argument("--host", default=DEFAULT_HOST, help="bind address (default 127.0.0.1; no auth!)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--root", type=Path, default=None, help="repo root passed to dispatch")
    p.add_argument("--local", type=Path, default=None, help="local overlay YAML passed to dispatch")
    a = p.parse_args(argv)
    try:
        import uvicorn
    except ImportError:
        print("devenv-serve requires the http extra: uv sync --extra http", file=__import__("sys").stderr)
        return 2
    uvicorn.run(create_app(a.root, a.local), host=a.host, port=a.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
