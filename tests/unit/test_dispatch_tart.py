"""deploy / manage dispatch through the tart orchestrator (FakeRunner, simulated darwin)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ART = {"kind": "vm_image", "name": "macos-base", "version": "1.0.0", "digest": "sha256:" + "0" * 64}
CFG = {"vm_name": "mac1", "ram_mb": 4096}


def run(name, args, workdir, runner, platform="darwin"):
    args = {**args, "_runner": runner, "_platform": platform}
    env = dispatch(Command(name, args), root=ROOT, local_path=FIXTURE, workdir=workdir)
    validate_envelope(env)
    return env


def deploy(workdir, runner, config=CFG, **extra):
    args = {"target_id": "darwin.dev", "artifact": ART, "orchestrator": "tart", "config": config, **extra}
    return run("deploy", args, workdir, runner)


LISTING = '[{"Name": "mac1", "Source": "local", "State": "running"}]'


def fake(fail: str | None = None) -> FakeRunner:
    def handler(argv):
        if argv[1] == fail:
            return RunResult(1, "", "boom")
        return RunResult(0, LISTING if argv[1] == "list" else "", "")

    return FakeRunner(handler, tools={"tart"})


def verbs(r: FakeRunner) -> list[tuple[str, str]]:
    return [(c[1], c[-1] if c[1] != "set" else c[2]) for c in r.calls]


def test_roundtrip(tmp_path) -> None:
    r = fake()
    env = deploy(tmp_path, r)
    assert env["ok"], env
    handle = env["data"]["handle"]
    assert handle["id"] == str((tmp_path / "tart" / "darwin.dev").resolve())
    assert verbs(r) == [("clone", "mac1"), ("set", "mac1")]
    assert deploy(tmp_path, r)["ok"] and len(r.calls) == 2  # same config is a no-op
    assert run("manage.status", {"handle": handle}, tmp_path, r)["data"]["phase"] == "running"
    for _ in range(2):
        assert run("manage.destroy", {"handle": handle}, tmp_path, r)["ok"]
    assert verbs(r)[2:] == [("list", "json"), ("stop", "mac1"), ("delete", "mac1")]


@pytest.mark.parametrize("listing,expected", [
    (LISTING, ("running", True)),
    ('[{"Name": "mac1", "Source": "local", "State": "stopped"}]', ("stopped", False)),
    ('[{"Name": "mac1", "Source": "OCI", "State": "running"}]', ("failed", False)),
    ("[]", ("failed", False)),
    ("not json", ("unknown", False)),
])
def test_status_reflects_tart_list(tmp_path, listing, expected) -> None:
    r = FakeRunner(lambda argv: RunResult(0, listing if argv[1] == "list" else "", ""), tools={"tart"})
    handle = deploy(tmp_path, r)["data"]["handle"]
    data = run("manage.status", {"handle": handle}, tmp_path, r)["data"]
    assert (data["phase"], data["healthy"]) == expected


def test_dry_run_never_touches_runner(tmp_path) -> None:
    r = fake()
    assert deploy(tmp_path, r, dry_run=True)["ok"]
    assert r.calls == [] and not (tmp_path / "tart").exists()


def test_failed_set_removes_the_clone(tmp_path) -> None:
    r = fake("set")
    assert deploy(tmp_path, r)["error"]["code"] == "dependency_fault"
    assert verbs(r)[-1] == ("delete", "mac1")
    assert not (tmp_path / "tart" / "darwin.dev").exists()


def test_replace_stops_and_deletes_old_vm(tmp_path) -> None:
    r = fake()
    deploy(tmp_path, r)
    assert deploy(tmp_path, r, config={"vm_name": "mac2"})["ok"]
    assert verbs(r)[2:] == [("stop", "mac1"), ("delete", "mac1"), ("clone", "mac2")]


def test_replace_keeps_state_when_old_vm_cannot_be_deleted(tmp_path) -> None:
    handle = deploy(tmp_path, fake())["data"]["handle"]
    r = fake("delete")
    assert deploy(tmp_path, r, config={"vm_name": "mac2"})["error"]["code"] == "dependency_fault"
    assert "clone" not in [c[1] for c in r.calls]
    assert run("manage.status", {"handle": handle}, tmp_path, r)["data"]["raw"]["vm_name"] == "mac1"


def test_failed_replace_clone_does_not_report_deployed(tmp_path) -> None:
    handle = deploy(tmp_path, fake())["data"]["handle"]
    r = fake("clone")
    assert not deploy(tmp_path, r, config={"vm_name": "mac2"})["ok"]
    st = run("manage.status", {"handle": handle}, tmp_path, r)
    assert st["ok"] and st["data"]["phase"] == "stopped"


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_unsupported_platform(tmp_path, platform) -> None:
    r = fake()
    args = {"target_id": "darwin.dev", "artifact": ART, "orchestrator": "tart", "config": CFG}
    assert run("deploy", args, tmp_path, r, platform)["error"]["code"] == "unsupported_platform"
    assert r.calls == []


def test_rejects_remote_host_and_foreign_handle(tmp_path) -> None:
    r = fake()
    assert deploy(tmp_path, r, host_id="apple-ws-01")["error"]["path"] == "host_id"
    handle = {"orchestrator": "tart", "target_id": "darwin.dev", "host_id": "local",
              "id": str(tmp_path / "elsewhere" / "tart" / "darwin.dev"), "created_at": "2026-01-01T00:00:00Z"}
    assert run("manage.destroy", {"handle": handle, "force": True}, tmp_path, r)["error"]["path"] == "handle.id"
    assert r.calls == []
