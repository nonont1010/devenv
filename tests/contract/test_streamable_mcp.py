"""Contract: streamable HTTP MCP endpoint on devenv-lan."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")

from starlette.testclient import TestClient  # noqa: E402

from devenv.surfaces.lan_mcp_http import create_app, origin_allowed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(bind_host="127.0.0.1", root=ROOT, local_path=FIXTURE))


def test_origin_allowed_helpers() -> None:
    assert origin_allowed(None, request_host="127.0.0.1:8791")
    assert origin_allowed("http://127.0.0.1:3000", request_host="127.0.0.1:8791")
    assert origin_allowed("http://LAB_HOST:8791", request_host="LAB_HOST:8791")
    assert not origin_allowed("https://evil.example", request_host="LAB_HOST:8791")


def test_mcp_initialize_json(client: TestClient) -> None:
    r = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert body["result"]["protocolVersion"].startswith("2025")
    assert body["result"]["capabilities"]["tools"] == {}


def test_mcp_tools_list_and_call(client: TestClient) -> None:
    listed = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        headers={"Accept": "application/json"},
    )
    assert listed.status_code == 200
    names = {t["name"] for t in listed.json()["result"]["tools"]}
    assert "devenv_hosts_list" in names

    called = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "devenv_hosts_list", "arguments": {}},
        },
        headers={"Accept": "application/json"},
    )
    assert called.status_code == 200
    env = called.json()["result"]["structuredContent"]
    assert env["ok"] is True
    assert env["command"] == "hosts list"


def test_mcp_sse_when_preferred(client: TestClient) -> None:
    r = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 4, "method": "ping", "params": {}},
        headers={"Accept": "text/event-stream, application/json"},
    )
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    assert "data:" in r.text
    line = next(ln for ln in r.text.splitlines() if ln.startswith("data:"))
    payload = json.loads(line.removeprefix("data:").strip())
    assert payload["id"] == 4
    assert payload["result"] == {}


def test_mcp_notification_accepted(client: TestClient) -> None:
    r = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert r.status_code == 202


def test_mcp_get_sse(client: TestClient) -> None:
    bad = client.get("/mcp", headers={"Accept": "application/json"})
    assert bad.status_code == 405
    ok = client.get("/mcp", headers={"Accept": "text/event-stream"})
    assert ok.status_code == 200
    assert "text/event-stream" in ok.headers["content-type"]


def test_mcp_rejects_bad_origin(client: TestClient) -> None:
    r = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 9, "method": "ping", "params": {}},
        headers={"Accept": "application/json", "Origin": "https://evil.example"},
    )
    assert r.status_code == 403
