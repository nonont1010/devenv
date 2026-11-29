"""TC-13: MCP surface rejects literal secrets and unauthenticated calls when gated."""

import json
import subprocess
import sys

import pytest

from devenv.core.envelope import validate_envelope
from devenv.surfaces import mcp_server as m


def _authz(env):
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "authz"
    return env


@pytest.mark.parametrize("key", ["token", "password", "TOKEN"])
def test_literal_secret_rejected(key):
    env = _authz(m.call_tool("devenv_hosts_list", {key: "s3cr3t-value"}))
    assert "s3cr3t-value" not in json.dumps(env)


def test_nested_literal_token_rejected_on_deploy():
    env = _authz(m.call_tool("devenv_deploy", {
        "target_id": "t", "artifact": {}, "config": {"token": "hunter2"}}))
    assert "hunter2" not in json.dumps(env)


def test_env_name_form_not_rejected_as_literal(monkeypatch):
    env = m.call_tool("devenv_hosts_list", {"token_env": "SOME_VAR"})
    validate_envelope(env)
    assert env.get("error", {}).get("code") != "authz"


def test_auth_gate_requires_token(monkeypatch):
    monkeypatch.setenv("DEVENV_MCP_REQUIRE_AUTH", "1")
    monkeypatch.setenv("DEVENV_MCP_TOKEN", "good")
    monkeypatch.setenv("CLIENT_TOK", "bad")
    _authz(m.call_tool("devenv_hosts_list", {}))
    _authz(m.call_tool("devenv_hosts_list", {"auth_token_env": "MISSING_VAR"}))
    _authz(m.call_tool("devenv_hosts_list", {"auth_token_env": "CLIENT_TOK"}))
    monkeypatch.setenv("CLIENT_TOK", "good")
    env = m.call_tool("devenv_hosts_list", {"auth_token_env": "CLIENT_TOK"})
    validate_envelope(env)
    assert env["ok"] is True


def test_auth_gate_fails_closed_without_server_token(monkeypatch):
    monkeypatch.setenv("DEVENV_MCP_REQUIRE_AUTH", "1")
    monkeypatch.delenv("DEVENV_MCP_TOKEN", raising=False)
    monkeypatch.setenv("EMPTY_TOK", "")
    _authz(m.call_tool("devenv_hosts_list", {"auth_token_env": "EMPTY_TOK"}))


def test_gate_off_by_default(monkeypatch):
    monkeypatch.delenv("DEVENV_MCP_REQUIRE_AUTH", raising=False)
    assert m.call_tool("devenv_hosts_list", {})["ok"] is True


def test_unknown_tool_and_bad_args_never_raise():
    for name, args in [("nope", {}), (None, None), ("devenv_hosts_list", "x")]:
        env = m.call_tool(name, args)  # type: ignore[arg-type]
        validate_envelope(env)
        assert env["error"]["code"] == "invalid_input"


def test_private_keys_not_forwarded():
    env = m.call_tool("devenv_hosts_probe", {"all": True, "_which": lambda _: "/x"})
    validate_envelope(env)


def test_registry_shape():
    tools = m.list_tools()
    assert len(tools) == len(m.TOOL_NAMES) >= 12
    assert {t["name"] for t in tools} == set(m.TOOL_NAMES)
    assert all(t["description"] and t["inputSchema"]["type"] == "object" for t in tools)


def test_stdio_roundtrip():
    reqs = "\n".join(json.dumps(r) for r in [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "devenv_hosts_list", "arguments": {"token": "x"}}},
    ]) + "\n"
    out = subprocess.run([sys.executable, "-m", "devenv.surfaces.mcp_server"], input=reqs,
                         capture_output=True, text=True, timeout=60).stdout.splitlines()
    r1, r2 = (json.loads(x) for x in out)
    assert len(r1["result"]["tools"]) == len(m.TOOL_NAMES)
    assert r2["result"]["isError"] is True
    assert r2["result"]["structuredContent"]["error"]["code"] == "authz"
