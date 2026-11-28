"""HTTP surface returns the same envelopes as core dispatch."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")  # required by starlette TestClient

from starlette.testclient import TestClient  # noqa: E402

from devenv.core.dispatch import Command, dispatch  # noqa: E402
from devenv.core.envelope import validate_envelope  # noqa: E402
from devenv.surfaces.http_api import create_app  # noqa: E402
from devenv.surfaces.mcp_server import TOOL_NAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(root=ROOT, local_path=FIXTURE))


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
    assert "devenv_hosts_list" in names


@pytest.mark.parametrize("name", ["hosts.list", "devenv_hosts_list"])
def test_post_command_hosts_list(client: TestClient, name: str) -> None:
    r = client.post("/api/command", json={"name": name, "args": {}})
    assert r.status_code == 200
    _assert_same(r.json(), _core("hosts.list"))


def test_get_hosts(client: TestClient) -> None:
    r = client.get("/api/hosts")
    assert r.status_code == 200
    env = r.json()
    _assert_same(env, _core("hosts.list"))
    assert env["ok"] is True


def test_query_params_override_paths() -> None:
    c = TestClient(create_app())
    r = c.get("/api/hosts", params={"root": str(ROOT), "local": str(FIXTURE)})
    _assert_same(r.json(), _core("hosts.list"))


@pytest.mark.parametrize("path,name", [
    ("/api/doctor", "doctor"),
    ("/api/targets", "targets.list"),
    ("/api/orchestrators", "orchestrators.list"),
    ("/api/guests", "guests.list"),
])
def test_get_parity(client: TestClient, path: str, name: str) -> None:
    r = client.get(path)
    env = r.json()
    _assert_same(env, _core(name))
    assert r.status_code == 200


def test_unknown_command_is_invalid_input_not_500(client: TestClient) -> None:
    r = client.post("/api/command", json={"name": "nope.nothing", "args": {}})
    assert r.status_code == 400
    env = r.json()
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "invalid_input"


@pytest.mark.parametrize("kwargs", [
    {"content": b"{not json", "headers": {"content-type": "application/json"}},
    {"json": [1, 2]},
    {"json": {"name": "hosts.list", "args": "x"}},
    {"content": b"{}", "headers": {"content-type": "text/plain"}},
])
def test_malformed_body_is_invalid_input(client: TestClient, kwargs: dict) -> None:
    r = client.post("/api/command", **kwargs)
    assert r.status_code == 400
    env = r.json()
    validate_envelope(env)
    assert env["error"]["code"] == "invalid_input"


def test_literal_secret_rejected(client: TestClient) -> None:
    r = client.post("/api/command", json={"name": "hosts.probe", "args": {"token": "hunter2"}})
    env = r.json()
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "authz"
    assert "hunter2" not in r.text


def test_cors_localhost_only(client: TestClient) -> None:
    ok = client.get("/api/health", headers={"origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.get("/api/health", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_non_local_host_header_rejected(client: TestClient) -> None:
    r = client.get("/api/health", headers={"host": "evil.example"})
    assert r.status_code == 400


def test_root_serves_html(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
