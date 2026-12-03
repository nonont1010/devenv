"""Authz gate for lab discovery HTTP (ADR 0003)."""

from __future__ import annotations

import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")

from starlette.testclient import TestClient  # noqa: E402

from devenv.surfaces import lab_catalog_http as lab  # noqa: E402


@pytest.fixture()
def loopback_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("DEVENV_LAB_REQUIRE_AUTH", raising=False)
    monkeypatch.delenv("DEVENV_LAB_TOKEN", raising=False)
    return TestClient(lab.create_app(bind_host="127.0.0.1"))


def test_loopback_open_by_default(loopback_client: TestClient) -> None:
    assert loopback_client.get("/lab/health").status_code == 200
    assert loopback_client.get("/lab/catalog").status_code == 200


def test_require_auth_on_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVENV_LAB_REQUIRE_AUTH", "1")
    monkeypatch.setenv("DEVENV_LAB_TOKEN", "good-token")
    client = TestClient(lab.create_app(bind_host="127.0.0.1"))
    denied = client.get("/lab/health")
    assert denied.status_code == 401
    body = denied.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "authz"
    assert "good-token" not in denied.text

    bad = client.get("/lab/health", headers={"Authorization": "Bearer wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "authz"

    ok = client.get("/lab/health", headers={"Authorization": "Bearer good-token"})
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}


def test_non_loopback_requires_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_LAB_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("DEVENV_LAB_TOKEN", "lan-secret")
    client = TestClient(lab.create_app(bind_host="0.0.0.0"))
    assert client.get("/lab/catalog").status_code == 401
    ok = client.get(
        "/lab/catalog",
        headers={"Authorization": "Bearer lan-secret"},
    )
    assert ok.status_code == 200
    assert "lan-secret" not in ok.text


def test_main_refuses_lan_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_LAB_TOKEN", raising=False)
    rc = lab.main(["--host", "0.0.0.0", "--port", "8790"])
    assert rc == 10


def test_auth_required_helpers() -> None:
    assert lab.is_loopback_host("127.0.0.1")
    assert lab.is_loopback_host("localhost")
    assert lab.is_loopback_host("::1")
    assert not lab.is_loopback_host("0.0.0.0")
    assert lab.auth_required("0.0.0.0") is True
