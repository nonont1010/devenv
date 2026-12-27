"""Authenticated devenv-lan callers are read-only unless the server opts in."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import COMMANDS, Command, dispatch

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
WRITES = ["deploy", "manage.destroy", "build", "test", "pipeline.run", "provision.host",
          "registry.publish", "registry.pull", "trust.sign", "trust.verify"]


@pytest.fixture(autouse=True)
def _default(monkeypatch):
    monkeypatch.delenv("DEVENV_LAB_ALLOW_WRITE", raising=False)


def run(name, args=None, remote=True):
    return dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, remote=remote)


def _refused(env) -> bool:
    return bool(env.get("error")) and env["error"]["code"] == "authz"


@pytest.mark.parametrize("name", WRITES)
def test_writes_are_refused(name) -> None:
    assert _refused(run(name))  # remote only: running ``test`` for real would recurse into this suite


def test_every_command_is_classified() -> None:
    reads = sorted(set(COMMANDS) - set(WRITES))
    assert not [n for n in reads if _refused(run(n))]


def test_local_callers_are_not_gated() -> None:
    assert not _refused(run("registry.pull", remote=False))


def test_opt_in_allows_writes(monkeypatch) -> None:
    monkeypatch.setenv("DEVENV_LAB_ALLOW_WRITE", "1")
    assert not _refused(run("registry.pull"))


@pytest.mark.parametrize("args", [{"name": "p", "workdir": "/tmp"}, {"name": "../../x"}])
def test_pipeline_status_paths_are_refused(args) -> None:
    assert _refused(run("pipeline.status", args))


def test_http_surface(monkeypatch) -> None:
    pytest.importorskip("starlette")
    pytest.importorskip("httpx")
    from starlette.testclient import TestClient

    from devenv.surfaces.lan_mcp_http import create_app

    monkeypatch.setenv("DEVENV_LAB_TOKEN", "test-token")
    monkeypatch.setenv("DEVENV_LAB_REQUIRE_AUTH", "1")
    client = TestClient(create_app(bind_host="127.0.0.1", root=ROOT, local_path=FIXTURE))
    auth = {"Authorization": "Bearer test-token"}
    assert client.get("/api/hosts", headers=auth).status_code == 200
    denied = client.post("/api/command", json={"name": "build", "args": {}}, headers=auth)
    assert denied.status_code == 401 and denied.json()["error"]["code"] == "authz"
    assert client.get("/api/hosts?root=/tmp", headers=auth).status_code == 403
