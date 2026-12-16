"""Contract: LAN MCP/HTTP returns the same envelopes as core dispatch."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")

from starlette.testclient import TestClient  # noqa: E402

from devenv.core.dispatch import Command, dispatch  # noqa: E402
from devenv.core.envelope import validate_envelope  # noqa: E402
from devenv.discovery import default_catalog  # noqa: E402
from devenv.surfaces.lan_mcp_http import create_app  # noqa: E402
from devenv.surfaces.mcp_server import TOOL_NAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(bind_host="127.0.0.1", root=ROOT, local_path=FIXTURE))


def _core(name: str) -> dict:
    return dispatch(Command(name, {}), root=ROOT, local_path=FIXTURE)


def _assert_same(env: dict, ref: dict) -> None:
    validate_envelope(env)
    for k in ("ok", "command", "host", "exit_code", "data"):
        assert json.dumps(env.get(k), sort_keys=True) == json.dumps(ref.get(k), sort_keys=True), k
    assert set(env) == set(ref)


def test_health_and_tools(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"ok": True}
    names = client.get("/api/tools").json()
    assert set(names) == set(TOOL_NAMES)


@pytest.mark.parametrize("name", ["hosts.list", "devenv_hosts_list"])
def test_post_command_hosts_list(client: TestClient, name: str) -> None:
    r = client.post("/api/command", json={"name": name, "args": {}})
    assert r.status_code == 200
    _assert_same(r.json(), _core("hosts.list"))


def test_get_hosts(client: TestClient) -> None:
    r = client.get("/api/hosts")
    assert r.status_code == 200
    _assert_same(r.json(), _core("hosts.list"))


def test_catalog_marks_lan_available() -> None:
    lan = next(e for e in default_catalog().entries if e.id == "devenv.mcp.lan")
    assert lan.status == "available"
    assert lan.how_to_connect["transport"] == "lan_mcp"
    assert lan.how_to_connect["command"] == "devenv-lan"
    assert lan.how_to_connect["default_port"] == 8791
    assert lan.how_to_connect["auth"]["token_env"] == "DEVENV_LAB_TOKEN"
    assert "/api/command" in lan.how_to_connect["command_url"]


def test_unknown_command_is_invalid_input(client: TestClient) -> None:
    r = client.post("/api/command", json={"name": "nope.nothing", "args": {}})
    assert r.status_code == 400
    env = r.json()
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "invalid_input"
