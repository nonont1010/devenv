"""Authenticated LAN MCP/HTTP surface (ADR 0003 option B + streamable MCP).

Endpoints
---------
* ``GET /api/health`` → ``{"ok": true}``
* ``GET /api/tools`` → tool name list (same as stdio MCP)
* ``POST /api/command`` → ``{name, args}`` → DevenvCommandEnvelope
* GET convenience routes: ``/api/hosts``, ``/api/targets``, ``/api/doctor``,
  ``/api/orchestrators``, ``/api/guests``
* ``GET|POST /mcp`` → Streamable HTTP MCP (JSON-RPC; SSE when Accept prefers it)

Auth
----
Required when the bind host is not loopback **or** ``DEVENV_LAB_REQUIRE_AUTH=1``.
Bearer token must match ``DEVENV_LAB_TOKEN``. LAN bind without the token is
refused at process start (exit 10).

Network callers
---------------
When auth is required, callers are treated as remote and are **read-only** (list, show, doctor,
status): other commands, and the ``?root=`` / ``?local=`` query overrides, are refused unless the
server sets ``DEVENV_LAB_ALLOW_WRITE=1``. ``cvm`` and ``iacforge`` deploy/destroy additionally need
``DEVENV_LAB_ALLOW_SPEND=1``, and the OS keychain is never read. With writes allowed the token is
full trust (``build`` and ``pipeline.run`` execute commands).

Origin
------
When an ``Origin`` header is present it must match loopback or the request
``Host`` (DNS-rebinding guard). Missing Origin is allowed (agent/CLI clients).

Requires the ``http`` extra (``starlette`` + ``uvicorn``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..core.envelope import error_envelope, utc_now_iso
from ..core.errors import DevenvError
from .http_api import resolve_tool
from .lab_auth import (
    LOOPBACK_HOSTS,
    auth_error_body,
    auth_required,
    check_bearer,
    is_loopback_host,
    refuse_lan_without_token_message,
)
from .mcp_server import TOOL_NAMES, call_tool, handle_rpc, list_tools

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
    "origin_allowed",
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


def origin_allowed(origin: str | None, *, request_host: str) -> bool:
    """DNS-rebinding guard: missing Origin OK; present Origin must be loopback or request Host."""
    if origin is None or origin == "":
        return True
    try:
        parsed = urlparse(origin)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host in LOOPBACK_HOSTS:
        return True
    req = (request_host or "").split(":", 1)[0].lower().strip("[]")
    return bool(req) and host == req


def _wants_sse(accept: str) -> bool:
    parts = [p.strip().lower() for p in accept.split(",") if p.strip()]
    # Prefer SSE only when text/event-stream is listed and comes before application/json,
    # or when application/json is absent.
    if not any(p.startswith("text/event-stream") for p in parts):
        return False
    json_idx = next((i for i, p in enumerate(parts) if p.startswith("application/json")), None)
    sse_idx = next(i for i, p in enumerate(parts) if p.startswith("text/event-stream"))
    if json_idx is None:
        return True
    return sse_idx < json_idx


def _sse_message(payload: dict, *, event_id: str = "1") -> bytes:
    data = json.dumps(payload, separators=(",", ":"))
    return f"id: {event_id}\ndata: {data}\n\n".encode()


def create_app(
    *,
    bind_host: str = DEFAULT_HOST,
    root: Path | None = None,
    local_path: Path | None = None,
) -> Any:
    """Build the Starlette LAN MCP/HTTP app for *bind_host*."""
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route

    require = auth_required(bind_host)

    async def _gate(request: Request) -> JSONResponse | None:
        origin = request.headers.get("origin")
        host = request.headers.get("host") or bind_host
        if not origin_allowed(origin, request_host=host):
            return JSONResponse(
                {"ok": False, "error": {"code": "authz", "message": "origin not allowed", "retryable": False}},
                status_code=403,
            )
        if not require:
            return None
        err = check_bearer(request.headers)
        if err is not None:
            return JSONResponse(err, status_code=401)
        overrides = {"root", "local"} & set(request.query_params)
        if overrides and os.environ.get("DEVENV_LAB_ALLOW_WRITE") != "1":
            return JSONResponse(
                auth_error_body("network callers cannot override root/local; "
                                "set DEVENV_LAB_ALLOW_WRITE=1 on the server to allow it"),
                status_code=403,
            )
        return None

    def _paths(request: Request) -> tuple[Path | None, Path | None]:
        q = request.query_params
        r, loc = q.get("root"), q.get("local")
        return (Path(r) if r else root), (Path(loc) if loc else local_path)

    def _run(request: Request, tool: str, args: dict) -> JSONResponse:
        r, loc = _paths(request)
        env = call_tool(tool, args, root=r, local_path=loc, remote=require)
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

    async def mcp_get(request: Request) -> Response:
        denied = await _gate(request)
        if denied is not None:
            return denied
        accept = request.headers.get("accept", "")
        if "text/event-stream" not in accept.lower():
            return Response(status_code=405)
        # Standalone SSE listen stream: open and close with a comment (no server-push yet).
        body = b": devenv streamable mcp ready\n\n"
        return Response(body, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    async def mcp_post(request: Request) -> Response:
        denied = await _gate(request)
        if denied is not None:
            return denied
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return JSONResponse(
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Content-Type must be application/json"}},
                status_code=400,
            )
        try:
            body = json.loads(await request.body())
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}},
                status_code=400,
            )

        r, loc = _paths(request)
        accept = request.headers.get("accept", "application/json, text/event-stream")

        def _one(msg: Any) -> dict | None:
            return handle_rpc(msg, root=r, local_path=loc, remote=require)

        # Batch: list of messages
        if isinstance(body, list):
            responses: list[dict] = []
            only_notes = True
            for item in body:
                if isinstance(item, dict) and "id" in item and "method" in item:
                    only_notes = False
                resp = _one(item)
                if resp is not None:
                    responses.append(resp)
            if only_notes and not responses:
                return Response(status_code=202)
            if _wants_sse(accept):
                chunks = [_sse_message(resp, event_id=str(i + 1)) for i, resp in enumerate(responses)]
                return Response(b"".join(chunks), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
            if len(responses) == 1:
                return JSONResponse(responses[0])
            return JSONResponse(responses)

        if not isinstance(body, dict):
            return JSONResponse(
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}},
                status_code=400,
            )

        # Notification / response → 202
        if "method" in body and "id" not in body:
            _one(body)
            return Response(status_code=202)
        if "method" not in body and ("result" in body or "error" in body):
            return Response(status_code=202)

        resp = _one(body)
        if resp is None:
            return Response(status_code=202)
        if _wants_sse(accept):
            return Response(
                _sse_message(resp),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache"},
            )
        headers = {}
        if isinstance(body.get("method"), str) and body["method"] == "initialize":
            headers["Mcp-Session-Id"] = "devenv-local"
        return JSONResponse(resp, headers=headers)

    routes: list = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/tools", tools, methods=["GET"]),
        Route("/api/command", command, methods=["POST"]),
        *[Route(p, _make_get(t), methods=["GET"]) for p, t in _GET_ROUTES.items()],
        Route("/mcp", mcp_get, methods=["GET"]),
        Route("/mcp", mcp_post, methods=["POST"]),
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
