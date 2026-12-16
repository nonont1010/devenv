"""Authz gate for authenticated LAN MCP/HTTP (ADR 0003 option B)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")

from starlette.testclient import TestClient  # noqa: E402

from devenv.surfaces import lan_mcp_http as lan  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def loopback_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("DEVENV_LAB_REQUIRE_AUTH", raising=False)
    monkeypatch.delenv("DEVENV_LAB_TOKEN", raising=False)
    return TestClient(lan.create_app(bind_host="127.0.0.1", root=ROOT, local_path=FIXTURE))


def test_loopback_open_by_default(loopback_client: TestClient) -> None:
    assert loopback_client.get("/api/health").status_code == 200
    assert loopback_client.get("/api/tools").status_code == 200


def test_require_auth_on_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVENV_LAB_REQUIRE_AUTH", "1")
    monkeypatch.setenv("DEVENV_LAB_TOKEN", "good-token")
    client = TestClient(lan.create_app(bind_host="127.0.0.1", root=ROOT, local_path=FIXTURE))
    denied = client.get("/api/health")
    assert denied.status_code == 401
    body = denied.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "authz"
    assert "good-token" not in denied.text

    bad = client.post(
        "/api/command",
        json={"name": "hosts.list", "args": {}},
        headers={"Authorization": "Bearer wrong"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "authz"

    ok = client.post(
        "/api/command",
        json={"name": "hosts.list", "args": {}},
        headers={"Authorization": "Bearer good-token"},
    )
    assert ok.status_code == 200
    assert ok.json()["ok"] is True
    assert "good-token" not in ok.text


def test_non_loopback_requires_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_LAB_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("DEVENV_LAB_TOKEN", "lan-secret")
    client = TestClient(lan.create_app(bind_host="0.0.0.0", root=ROOT, local_path=FIXTURE))
    assert client.get("/api/tools").status_code == 401
    ok = client.get(
        "/api/tools",
        headers={"Authorization": "Bearer lan-secret"},
    )
    assert ok.status_code == 200
    assert "lan-secret" not in ok.text
    assert "devenv_hosts_list" in ok.json()


def test_main_refuses_lan_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_LAB_TOKEN", raising=False)
    rc = lan.main(["--host", "0.0.0.0", "--port", "8791"])
    assert rc == 10


def test_auth_required_helpers() -> None:
    assert lan.is_loopback_host("127.0.0.1")
    assert not lan.is_loopback_host("0.0.0.0")
    assert lan.auth_required("0.0.0.0") is True
