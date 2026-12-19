"""deploy / manage dispatch through the docker orchestrator (FakeDocker runner)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeDocker, FakeRunner

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ART = {"kind": "oci_image", "name": "example/app", "version": "1.0.0",
       "digest": "sha256:" + "a" * 64, "uri": "oci://registry.invalid/example/app:1.0.0"}
CFG = {"ports": {"8080": 18080}, "env": {"MODE": "test"}, "restart": "no"}


def run(name, args=None, **kw):
    env = dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, **kw)
    validate_envelope(env)
    return env


def deploy_args(runner, **extra):
    return {"target_id": "web", "artifact": ART, "orchestrator": "docker", "config": CFG,
            "_runner": runner, **extra}


def test_docker_deploy_status_destroy_roundtrip(tmp_path) -> None:
    fake = FakeDocker()
    env = run("deploy", deploy_args(fake), workdir=tmp_path)
    assert env["ok"] and env["host"] == "local"
    handle = env["data"]["handle"]
    assert handle["orchestrator"] == "docker" and handle["id"] == "devenv-local-web"
    assert env["data"]["endpoints"] == {"tcp/8080": "127.0.0.1:18080"}
    assert "devenv-local-web" in fake.containers

    st = run("manage.status", {"handle": handle, "_runner": fake})
    assert st["ok"] and st["data"]["phase"] == "running" and st["data"]["healthy"] is True

    for _ in range(2):  # idempotent
        d = run("manage.destroy", {"handle": handle, "_runner": fake})
        assert d["ok"] and d["data"]["destroyed"] is True
    assert not fake.containers
    st = run("manage.status", {"handle": handle, "_runner": fake})
    assert st["data"]["phase"] == "stopped" and st["data"]["healthy"] is False


def test_docker_redeploy_same_config_is_noop(tmp_path) -> None:
    fake = FakeDocker()
    first = run("deploy", deploy_args(fake), workdir=tmp_path)
    runs_before = sum(1 for c in fake.calls if c[1] == "run")
    second = run("deploy", deploy_args(fake), workdir=tmp_path)
    assert second["ok"]
    assert second["data"]["handle"]["created_at"] == first["data"]["handle"]["created_at"]
    assert sum(1 for c in fake.calls if c[1] == "run") == runs_before


def test_docker_dry_run_never_touches_runner(tmp_path) -> None:
    fake = FakeDocker()
    env = run("deploy", deploy_args(fake, dry_run=True), workdir=tmp_path)
    assert env["ok"] and env["data"]["dry_run"] is True
    assert fake.calls == []
    assert env["data"]["warnings"][0].startswith("dry-run: would run: docker run -d --name devenv-local-web")


@pytest.mark.parametrize("host_id", ["linux-farm-01", "apple-ws-01"])
def test_docker_rejects_non_local_host(tmp_path, host_id) -> None:
    fake = FakeDocker()
    env = run("deploy", deploy_args(fake, host_id=host_id), workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "host_id"
    assert fake.calls == []
    handle = {"orchestrator": "docker", "target_id": "web", "host_id": host_id,
              "id": "devenv-x-web", "created_at": "2026-01-01T00:00:00Z"}
    for cmd in ("manage.status", "manage.destroy"):
        assert run(cmd, {"handle": handle, "_runner": fake})["error"]["code"] == "invalid_input"
    assert fake.calls == []


def test_docker_daemon_down_is_retryable_dependency_fault(tmp_path) -> None:
    env = run("deploy", deploy_args(FakeDocker(daemon_up=False)), workdir=tmp_path)
    assert env["error"]["code"] == "dependency_fault" and env["error"]["retryable"] is True


def test_docker_missing_cli_is_missing_tool(tmp_path) -> None:
    env = run("deploy", deploy_args(FakeRunner(tools=set())), workdir=tmp_path)
    assert env["error"]["code"] == "missing_tool"


@pytest.mark.parametrize("bad", [
    {"artifact": {**ART, "kind": "file"}},
    {"config": {"ports": {"8080": "x"}}},
    {"config": {"privileged": True}},
    {"config": {"env": {"bad-key": "v"}}},
    {"target_id": "../etc"},
])
def test_docker_invalid_input(tmp_path, bad) -> None:
    fake = FakeDocker()
    env = run("deploy", {**deploy_args(fake), **bad}, workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input"
    assert fake.calls == []


def test_docker_handle_id_cannot_smuggle_flags() -> None:
    fake = FakeDocker()
    handle = {"orchestrator": "docker", "target_id": "web", "host_id": "local",
              "id": "--rm", "created_at": "2026-01-01T00:00:00Z"}
    env = run("manage.destroy", {"handle": handle, "_runner": fake})
    assert env["error"]["code"] == "invalid_input"
    assert fake.calls == []
