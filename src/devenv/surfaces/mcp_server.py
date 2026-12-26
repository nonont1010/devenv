"""MCP surface: thin adapter over ``devenv.core.dispatch`` (no MCP SDK required).

``call_tool`` / ``list_tools`` form an in-process registry usable by parity tests.
``python -m devenv.surfaces.mcp_server`` runs a minimal newline-delimited JSON-RPC
stdio loop (initialize, ping, tools/list, tools/call) without the ``mcp`` package.

Authz
-----
* Literal ``token`` / ``password`` / ``signing_identity`` argument values are rejected by
  core dispatch (``authz`` envelope); pass ``token_env`` (an env var *name*) or set
  ``DEVENV_SIGNING_IDENTITY`` in the environment instead.
* Remote unauthenticated MCP is OUT OF SCOPE. The stdio transport is local-only.
  An optional auth gate exists: with ``DEVENV_MCP_REQUIRE_AUTH=1`` every call must
  carry ``auth_token_env`` naming an environment variable whose value equals
  ``DEVENV_MCP_TOKEN``; otherwise the call returns an ``authz`` envelope.
  ``auth_token_env`` is consumed by the gate and never forwarded to dispatch.
"""

from __future__ import annotations

import hmac
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..core.dispatch import COMMANDS, Command, dispatch
from ..core.envelope import error_envelope, utc_now_iso
from ..core.errors import DevenvError

__all__ = ["TOOL_NAMES", "call_tool", "handle_rpc", "list_tools", "main"]

_STR = {"type": "string"}
_AUTH_PROP = {"auth_token_env": {"type": "string", "description": "Env var NAME holding the auth token"}}
_ARTIFACT = {
    "type": "object",
    "properties": {k: _STR for k in ("kind", "name", "version", "digest", "uri", "platform")},
    "required": ["kind", "name", "version", "digest"],
    "additionalProperties": False,
}
_HANDLE = {
    "type": "object",
    "properties": {k: _STR for k in ("orchestrator", "target_id", "host_id", "id", "created_at")},
    "required": ["orchestrator", "target_id", "host_id", "id", "created_at"],
    "additionalProperties": False,
}


def _schema(props: dict | None = None, required: list[str] | None = None) -> dict:
    s: dict = {"type": "object", "properties": {**(props or {}), **_AUTH_PROP},
               "additionalProperties": False}
    if required:
        s["required"] = required
    return s


# tool name -> (command name, description, inputSchema)
_TOOLS: dict[str, tuple[str, str, dict]] = {
    "devenv_hosts_list": ("hosts.list", "List configured hosts.", _schema()),
    "devenv_hosts_probe": (
        "hosts.probe", "Probe one host (host_id) or all hosts (all=true).",
        _schema({"host_id": _STR, "all": {"type": "boolean"}}),
    ),
    "devenv_hosts_doctor": (
        "hosts.doctor", "Run doctor checks for a host.", _schema({"host_id": _STR}, ["host_id"]),
    ),
    "devenv_targets_list": ("targets.list", "List deployment targets.", _schema()),
    "devenv_targets_show": (
        "targets.show", "Show one target.", _schema({"target_id": _STR}, ["target_id"]),
    ),
    "devenv_orchestrators_list": ("orchestrators.list", "List orchestrator drivers.", _schema()),
    "devenv_guests_list": ("guests.list", "List guest drivers.", _schema()),
    "devenv_doctor": ("doctor", "Run doctor checks across all hosts.", _schema()),
    "devenv_deploy": (
        "deploy", "Deploy an artifact to a target.",
        _schema(
            {
                "target_id": _STR, "artifact": _ARTIFACT, "orchestrator": _STR, "host_id": _STR,
                "config": {"type": "object"}, "dry_run": {"type": "boolean"},
            },
            ["target_id", "artifact"],
        ),
    ),
    "devenv_manage_status": (
        "manage.status", "Status of a deployment handle.", _schema({"handle": _HANDLE}, ["handle"]),
    ),
    "devenv_manage_destroy": (
        "manage.destroy", "Destroy a deployment.",
        _schema({"handle": _HANDLE, "force": {"type": "boolean"}}, ["handle"]),
    ),
    "devenv_provision_host": (
        "provision.host",
        "Install or plan a dev toolchain stack on a host.",
        _schema(
            {
                "host_id": _STR,
                "stack": {
                    "oneOf": [
                        {"type": "array", "items": _STR},
                        _STR,
                    ],
                },
                "dry_run": {"type": "boolean"},
                "force": {"type": "boolean"},
            },
            ["host_id"],
        ),
    ),
    "devenv_pipeline_run": (
        "pipeline.run",
        "Run a PipelineSpec YAML (verify_script stages require verify.sh PASS).",
        _schema(
            {
                "path": _STR,
                "workdir": _STR,
                "root": _STR,
                "stop_on_fail": {"type": "boolean"},
            },
            ["path"],
        ),
    ),
    "devenv_pipeline_status": (
        "pipeline.status",
        "Read last pipeline run state by metadata.name.",
        _schema({"name": _STR, "workdir": _STR}, ["name"]),
    ),
    "devenv_registry_publish": (
        "registry.publish",
        "Publish a local file into the artifact registry (local FS or OCI).",
        _schema(
            {
                "path": _STR,
                "name": _STR,
                "version": _STR,
                "kind": _STR,
                "platform": _STR,
                "root": _STR,
                "backend": _STR,
                "base_url": _STR,
                "require_token": {"type": "boolean"},
                "token_env": _STR,
            },
            ["path", "name", "version"],
        ),
    ),
    "devenv_registry_pull": (
        "registry.pull",
        "Pull an artifact from the registry to a destination path (local FS or OCI).",
        _schema(
            {
                "name": _STR,
                "dest": _STR,
                "version": _STR,
                "digest": _STR,
                "root": _STR,
                "backend": _STR,
                "base_url": _STR,
                "require_token": {"type": "boolean"},
                "token_env": _STR,
            },
            ["name", "dest"],
        ),
    ),
    "devenv_build": (
        "build",
        "Run an optional build command and produce an ArtifactRef from --artifact.",
        _schema(
            {
                "name": _STR,
                "version": _STR,
                "artifact": _STR,
                "command": _STR,
                "kind": _STR,
                "platform": _STR,
                "publish": {"type": "boolean"},
                "dry_run": {"type": "boolean"},
            },
            ["name", "version", "artifact"],
        ),
    ),
    "devenv_test": (
        "test",
        "Run scripts/verify.sh (--quick / --tier / --only) and return the PASS/FAIL gate line.",
        _schema(
            {
                "tier": _STR,
                "quick": {"type": "boolean"},
                "only": {"type": "array", "items": _STR},
            },
        ),
    ),
    "devenv_trust_doctor": (
        "trust.doctor",
        "Smoke-check mgtls binary (DEVENV_MGTLS_ROOT/PATH) and signing identity env.",
        _schema(),
    ),
    "devenv_trust_sign": (
        "trust.sign",
        "Sign an artifact digest using DEVENV_SIGNING_IDENTITY (env-injected).",
        _schema({"digest": _STR, "scheme": _STR}, ["digest"]),
    ),
    "devenv_trust_verify": (
        "trust.verify",
        "Verify a detached digest signature against DEVENV_SIGNING_IDENTITY.",
        _schema({"digest": _STR, "scheme": _STR, "value": _STR}, ["digest", "scheme", "value"]),
    ),
    "devenv_lab_catalog": (
        "lab.catalog",
        "List lab discovery catalog entries (ADR 0003). Optional base_url for HTTP hints.",
        _schema({"base_url": _STR}),
    ),
    "devenv_lab_catalog_get": (
        "lab.catalog_get",
        "Get one lab catalog entry by id.",
        _schema({"entry_id": _STR, "base_url": _STR}, ["entry_id"]),
    ),
}

assert all(cmd in COMMANDS for cmd, _, _ in _TOOLS.values()), "tool maps to unknown command"

TOOL_NAMES: frozenset[str] = frozenset(_TOOLS)


def list_tools() -> list[dict]:
    """Return ``[{name, description, inputSchema}, ...]`` sorted by name."""
    return [
        {"name": n, "description": _TOOLS[n][1], "inputSchema": json.loads(json.dumps(_TOOLS[n][2]))}
        for n in sorted(_TOOLS)
    ]


def _auth_gate(arguments: Mapping[str, Any]) -> DevenvError | None:
    if os.environ.get("DEVENV_MCP_REQUIRE_AUTH") != "1":
        return None
    expected = os.environ.get("DEVENV_MCP_TOKEN", "")
    env_name = arguments.get("auth_token_env")
    if not expected or not isinstance(env_name, str) or not env_name:
        return DevenvError("authz", "authentication required: provide auth_token_env (env var name)",
                           path="auth_token_env")
    supplied = os.environ.get(env_name, "")
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        return DevenvError("authz", "authentication failed", path="auth_token_env")
    return None


def call_tool(
    name: str,
    arguments: dict | None = None,
    *,
    root: Path | None = None,
    local_path: Path | None = None,
    workdir: Path | None = None,
    remote: bool = False,
) -> dict:
    """Invoke one tool and return a DevenvCommandEnvelope dict. Never raises."""
    started = utc_now_iso()
    try:
        entry = _TOOLS.get(name) if isinstance(name, str) else None
        if entry is None:
            return error_envelope(
                str(name) if isinstance(name, str) and name else "unknown",
                DevenvError("invalid_input", f"unknown tool: {name!r}; known: {', '.join(sorted(_TOOLS))}",
                            path="name"),
                started_at=started,
            )
        label = COMMANDS[entry[0]][0]
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return error_envelope(label, DevenvError("invalid_input", "arguments must be an object",
                                                     path="arguments"), started_at=started)
        denied = _auth_gate(arguments)
        if denied is not None:
            return error_envelope(label, denied, started_at=started)
        # Drop the auth key and any underscore-private keys (e.g. test-only ``_which`` hooks)
        # so remote callers can't inject non-JSON behavior into dispatch.
        args = {k: v for k, v in arguments.items()
                if k != "auth_token_env" and not (isinstance(k, str) and k.startswith("_"))}
        return dispatch(Command(entry[0], args), root=root, local_path=local_path, workdir=workdir,
                        remote=remote)
    except Exception as exc:  # noqa: BLE001 - surface must never raise
        return error_envelope("unknown", DevenvError("internal", f"internal error: {type(exc).__name__}"),
                              started_at=started)


# ---------------------------------------------------------------- JSON-RPC (stdio + streamable HTTP)
_PROTOCOL = "2024-11-05"
_STREAMABLE_PROTOCOL = "2025-03-26"


def handle_rpc(
    msg: Any,
    *,
    root: Path | None = None,
    local_path: Path | None = None,
    protocol_version: str | None = None,
    remote: bool = False,
) -> dict | None:
    """Handle one MCP JSON-RPC message. Notifications return ``None``."""
    if not isinstance(msg, dict) or "method" not in msg:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    method, mid, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:  # notification
        return None

    def ok(result: Any) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        negotiated = protocol_version or _PROTOCOL
        if isinstance(params, dict):
            requested = params.get("protocolVersion")
            if isinstance(requested, str) and requested.startswith("2025"):
                negotiated = _STREAMABLE_PROTOCOL
            elif isinstance(requested, str) and requested:
                negotiated = requested
        return ok({
            "protocolVersion": negotiated,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "devenv", "version": "0"},
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": list_tools()})
    if method == "tools/call":
        if not isinstance(params, dict):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "invalid params"}}
        env = call_tool(
            params.get("name"),
            params.get("arguments"),
            root=root,
            local_path=local_path,
            remote=remote,
        )
        return ok({"content": [{"type": "text", "text": json.dumps(env)}],
                   "structuredContent": env, "isError": not env.get("ok", False)})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main(argv: list[str] | None = None) -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle_rpc(json.loads(line))
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
