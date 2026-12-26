"""deploy / manage dispatch through the proxmox scaffold (state only, simulated linux)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeRunner

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ART = {"kind": "vm_image", "name": "linux-base", "version": "1.0.0", "digest": "sha256:" + "0" * 64}
CFG = {"cores": 2, "memory_mb": 2048}


def run(name, args, workdir, platform="linux"):
    env = dispatch(Command(name, {**args, "_platform": platform}), root=ROOT, local_path=FIXTURE, workdir=workdir)
    validate_envelope(env)
    return env


def deploy(workdir, platform="linux", **extra):
    args = {"target_id": "linux.dev", "artifact": ART, "orchestrator": "proxmox", "config": CFG, **extra}
    return run("deploy", args, workdir, platform)


def test_roundtrip_never_claims_a_running_vm(tmp_path) -> None:
    env = deploy(tmp_path)
    assert env["ok"], env
    assert any("scaffold" in w for w in env["warnings"])
    handle = env["data"]["handle"]
    assert handle["id"] == str((tmp_path / "proxmox" / "linux.dev").resolve())
    st = run("manage.status", {"handle": handle}, tmp_path)["data"]
    assert (st["phase"], st["healthy"], st["raw"]["cores"]) == ("unknown", False, 2)
    for _ in range(2):
        assert run("manage.destroy", {"handle": handle}, tmp_path)["ok"]
    assert run("manage.status", {"handle": handle}, tmp_path)["data"]["phase"] == "stopped"


def test_never_runs_a_command(tmp_path) -> None:
    r = FakeRunner(tools={"pvesh"})
    assert deploy(tmp_path, _runner=r)["ok"]
    assert r.calls == []


def test_dry_run_writes_nothing(tmp_path) -> None:
    assert deploy(tmp_path, dry_run=True)["ok"]
    assert not (tmp_path / "proxmox").exists()


def test_bad_config(tmp_path) -> None:
    assert deploy(tmp_path, config={"vmid": 1})["error"]["code"] == "invalid_input"
    assert not (tmp_path / "proxmox").exists()


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_unsupported_platform(tmp_path, platform) -> None:
    assert deploy(tmp_path, platform)["error"]["code"] == "unsupported_platform"
    assert not (tmp_path / "proxmox").exists()


def test_rejects_remote_host_and_foreign_handle(tmp_path) -> None:
    assert deploy(tmp_path, host_id="proxmox-01")["error"]["path"] == "host_id"
    handle = {"orchestrator": "proxmox", "target_id": "linux.dev", "host_id": "local",
              "id": str(tmp_path / "elsewhere" / "proxmox" / "linux.dev"), "created_at": "2026-01-01T00:00:00Z"}
    assert run("manage.destroy", {"handle": handle, "force": True}, tmp_path)["error"]["path"] == "handle.id"
