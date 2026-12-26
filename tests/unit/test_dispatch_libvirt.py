"""deploy / manage dispatch through the libvirt orchestrator (FakeRunner, fake devvm root)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.libvirt import ENV_LIN_ROOT, ENV_WIN_ROOT
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ART = {"kind": "vm_image", "name": "ubuntu-base", "version": "1.0.0", "digest": "sha256:" + "0" * 64}
CFG = {"vm_name": "dev1", "guest": "ubuntu", "ram_mb": 4096}


def run(name, args=None, **kw):
    env = dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, **kw)
    validate_envelope(env)
    return env


def vm_running(argv):
    return RunResult(0, "running\n" if argv[-1] == "status" else "ok", "")


def fake(handler=None) -> FakeRunner:
    return FakeRunner(handler or vm_running, tools={"virsh", "bash"})


def deploy_args(runner, **extra):
    return {"target_id": "linux.dev", "artifact": ART, "orchestrator": "libvirt", "config": CFG,
            "_runner": runner, "_tool_root": "/fake/devvm", "_platform": "linux", **extra}


def provisions(r: FakeRunner) -> int:
    return sum(1 for c in r.calls if c[0] == "/fake/devvm/provision.sh")


def test_libvirt_deploy_status_destroy_roundtrip(tmp_path) -> None:
    r = fake()
    env = run("deploy", deploy_args(r), workdir=tmp_path)
    assert env["ok"] and env["host"] == "local"
    handle = env["data"]["handle"]
    state = tmp_path / "libvirt" / "linux.dev"
    assert handle["orchestrator"] == "libvirt" and handle["id"] == str(state.resolve())
    assert env["data"]["endpoints"] == {"vm_name": "dev1", "state_dir": str(state.resolve())}
    assert provisions(r) == 1
    marker = json.loads((state / "state.json").read_text())
    assert marker["vm_name"] == "dev1" and marker["ram_mb"] == 4096 and marker["artifact_digest"] == ART["digest"]

    hook = {"_runner": r, "_tool_root": "/fake/devvm", "_platform": "linux"}
    st = run("manage.status", {"handle": handle, **hook}, workdir=tmp_path)
    assert st["ok"] and st["data"]["phase"] == "running" and st["data"]["healthy"] is True

    for _ in range(2):  # idempotent
        d = run("manage.destroy", {"handle": handle, **hook}, workdir=tmp_path)
        assert d["ok"] and d["data"]["destroyed"] is True
    assert not state.exists()
    destroys = [c for c in r.calls if c[:2] == ["bash", "-c"]]
    assert len(destroys) == 1 and destroys[0][-1] == "/fake/devvm/vm.sh"
    st = run("manage.status", {"handle": handle, **hook}, workdir=tmp_path)
    assert st["data"]["phase"] == "stopped" and st["data"]["healthy"] is False


def test_libvirt_redeploy_same_config_is_noop(tmp_path) -> None:
    r = fake()
    first = run("deploy", deploy_args(r), workdir=tmp_path)
    second = run("deploy", deploy_args(r), workdir=tmp_path)
    assert second["ok"] and provisions(r) == 1
    assert second["data"]["handle"]["created_at"] == first["data"]["handle"]["created_at"]
    run("deploy", deploy_args(r, config={**CFG, "ram_mb": 8192}), workdir=tmp_path)
    assert provisions(r) == 2


def test_libvirt_dry_run_never_touches_runner(tmp_path) -> None:
    r = fake()
    env = run("deploy", deploy_args(r, dry_run=True), workdir=tmp_path)
    assert env["ok"] and env["data"]["dry_run"] is True
    assert "would provision VM 'dev1'" in env["data"]["warnings"][0]
    assert r.calls == [] and not (tmp_path / "libvirt").exists()


def test_libvirt_default_workdir_is_stable_repo_state_dir() -> None:
    env = run("deploy", deploy_args(fake(), dry_run=True))
    assert env["data"]["handle"]["id"] == str(ROOT / "target" / "devenv" / "libvirt" / "linux.dev")


def test_libvirt_provision_failure_is_dependency_fault_and_leaves_nothing(tmp_path) -> None:
    r = fake(lambda argv: RunResult(3, "", "virt-install: no space"))
    env = run("deploy", deploy_args(r), workdir=tmp_path)
    assert env["error"]["code"] == "dependency_fault" and "no space" in env["error"]["message"]
    assert not (tmp_path / "libvirt" / "linux.dev").exists()


def test_libvirt_missing_tool_root_is_missing_tool(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(ENV_LIN_ROOT, raising=False)
    monkeypatch.delenv(ENV_WIN_ROOT, raising=False)
    args = deploy_args(fake())
    del args["_tool_root"]
    env = run("deploy", args, workdir=tmp_path)
    assert env["error"]["code"] == "missing_tool" and ENV_LIN_ROOT in env["error"]["message"]


@pytest.mark.parametrize("host_id", ["linux-farm-01", "apple-ws-01"])
def test_libvirt_rejects_non_local_host(tmp_path, host_id) -> None:
    r = fake()
    env = run("deploy", deploy_args(r, host_id=host_id), workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "host_id"
    assert r.calls == []


@pytest.mark.parametrize("plat", ["darwin", "win32"])
def test_libvirt_unsupported_platform_is_refused(tmp_path, plat) -> None:
    r = fake()
    for extra in ({}, {"dry_run": True}):
        env = run("deploy", deploy_args(r, _platform=plat, **extra), workdir=tmp_path)
        assert env["error"]["code"] == "unsupported_platform" and env["exit_code"] == 6
    assert r.calls == [] and not (tmp_path / "libvirt").exists()


@pytest.mark.parametrize("bad", [
    {"config": {"guest": "ubuntu"}},
    {"config": {**CFG, "vm_name": "Bad_Name"}},
    {"config": {**CFG, "ram_mb": "lots"}},
    {"config": {**CFG, "virsh_uri": "qemu+ssh://x/system"}},
    {"artifact": {**ART, "digest": "md5:abc"}},
    {"target_id": "../etc"},
])
def test_libvirt_invalid_input(tmp_path, bad) -> None:
    r = fake()
    env = run("deploy", {**deploy_args(r), **bad}, workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input"
    assert r.calls == []


def test_libvirt_handle_outside_state_dir_is_refused(tmp_path) -> None:
    victim = tmp_path / "elsewhere" / "libvirt" / "linux.dev"
    victim.mkdir(parents=True)
    (victim / "state.json").write_text(json.dumps({"vm_name": "dev1"}))
    handle = {"orchestrator": "libvirt", "target_id": "linux.dev", "host_id": "local",
              "id": str(victim), "created_at": "2026-01-01T00:00:00Z"}
    r = fake()
    hook = {"_runner": r, "_tool_root": "/fake/devvm", "_platform": "linux"}
    wd = tmp_path / "wd"
    for cmd in ("manage.status", "manage.destroy"):
        env = run(cmd, {"handle": handle, **hook, "force": True}, workdir=wd)
        assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "handle.id"
    traversal = {**handle, "id": str(wd / "libvirt" / ".." / ".." / "elsewhere" / "libvirt" / "linux.dev")}
    assert run("manage.destroy", {"handle": traversal, **hook}, workdir=wd)["error"]["code"] == "invalid_input"
    assert r.calls == [] and (victim / "state.json").exists()
