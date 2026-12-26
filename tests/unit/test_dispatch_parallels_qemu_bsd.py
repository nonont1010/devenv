"""deploy / manage dispatch through the parallels and qemu_bsd orchestrators.

Both are ``VmFacadeDriver`` subclasses over the ``win-devvm`` scripts, so one parametrized
suite covers them (FakeRunner, fake devvm root, simulated platform via ``_platform``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.libvirt import ENV_LIN_ROOT, ENV_WIN_ROOT
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
TOOL_ROOT = "/fake/win-devvm"
DIGEST = "sha256:" + "0" * 64


@dataclass(frozen=True)
class Spec:
    orch: str
    platform: str  # a platform the driver declares
    foreign: tuple[str, ...]  # sys.platform values it must refuse
    foreign_family: tuple[str, ...]  # how those are named in the error
    tools: frozenset[str]
    target: str
    art_name: str
    cfg: dict
    default_guest: str
    hypervisor: str


PARALLELS = Spec(
    "parallels", "darwin", ("linux", "win32"), ("linux", "windows"), frozenset({"prlctl", "bash"}),
    "windows.dev", "windows11-base", {"vm_name": "win1", "guest": "windows11", "ram_mb": 8192},
    "windows11", "parallels",
)
QEMU_BSD = Spec(
    "qemu_bsd", "linux", ("win32", "freebsd14"), ("windows", "freebsd"),
    frozenset({"qemu-system-x86_64", "bash"}),
    "freebsd.dev", "freebsd-base", {"vm_name": "bsd1", "guest": "freebsd", "ram_mb": 2048},
    "freebsd", "libvirt",
)
SPECS = [PARALLELS, QEMU_BSD]
both = pytest.mark.parametrize("s", SPECS, ids=[s.orch for s in SPECS])


def vm_running(argv):
    return RunResult(0, "running\n" if argv[-1] == "status" else "ok", "")


class EnvRunner(FakeRunner):
    """FakeRunner that also records the environment each call received."""

    def __init__(self, handler=None, tools=frozenset()) -> None:
        super().__init__(handler, tools=tools)
        self.envs: list[dict[str, str]] = []

    def run(self, argv, *, timeout_s=120, cwd=None, env=None) -> RunResult:
        self.envs.append(dict(env or {}))
        return super().run(argv, timeout_s=timeout_s, cwd=cwd, env=env)


def run(name, args=None, **kw):
    env = dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, **kw)
    validate_envelope(env)
    return env


def fake(s: Spec, handler=None) -> EnvRunner:
    return EnvRunner(handler or vm_running, tools=s.tools)


def art(s: Spec) -> dict:
    return {"kind": "vm_image", "name": s.art_name, "version": "1.0.0", "digest": DIGEST}


def hook(s: Spec, runner) -> dict:
    return {"_runner": runner, "_tool_root": TOOL_ROOT, "_platform": s.platform}


def deploy_args(s: Spec, runner, **extra):
    return {"target_id": s.target, "artifact": art(s), "orchestrator": s.orch, "config": s.cfg,
            **hook(s, runner), **extra}


def provisions(r: FakeRunner) -> int:
    return sum(1 for c in r.calls if c[0] == f"{TOOL_ROOT}/provision.sh")


@both
def test_deploy_status_destroy_roundtrip(tmp_path, s: Spec) -> None:
    r = fake(s)
    env = run("deploy", deploy_args(s, r), workdir=tmp_path)
    assert env["ok"] and env["host"] == "local"
    handle = env["data"]["handle"]
    state = tmp_path / s.orch / s.target
    assert handle["orchestrator"] == s.orch and handle["id"] == str(state.resolve())
    assert env["data"]["endpoints"] == {"vm_name": s.cfg["vm_name"], "state_dir": str(state.resolve())}
    assert provisions(r) == 1
    marker = json.loads((state / "state.json").read_text())
    assert marker["driver"] == s.orch and marker["vm_name"] == s.cfg["vm_name"]
    assert marker["ram_mb"] == s.cfg["ram_mb"] and marker["artifact_digest"] == DIGEST
    # what the backend scripts are told: this is what tells the three VM facades apart
    penv = r.envs[0]
    assert penv["HYPERVISOR"] == s.hypervisor and penv["GUEST"] == s.cfg["guest"]
    assert penv["VM_NAME"] == s.cfg["vm_name"] and penv["VM_RAM_MB"] == str(s.cfg["ram_mb"])
    assert penv["VM_DIR"] == str(state.resolve() / "vm")

    st = run("manage.status", {"handle": handle, **hook(s, r)}, workdir=tmp_path)
    assert st["ok"] and st["data"]["phase"] == "running" and st["data"]["healthy"] is True

    for _ in range(2):  # idempotent
        d = run("manage.destroy", {"handle": handle, **hook(s, r)}, workdir=tmp_path)
        assert d["ok"] and d["data"]["destroyed"] is True
    assert not state.exists()
    destroys = [c for c in r.calls if c[:2] == ["bash", "-c"]]
    assert len(destroys) == 1 and destroys[0][-1] == f"{TOOL_ROOT}/vm.sh"
    st = run("manage.status", {"handle": handle, **hook(s, r)}, workdir=tmp_path)
    assert st["data"]["phase"] == "stopped" and st["data"]["healthy"] is False


@both
def test_redeploy_same_config_is_noop(tmp_path, s: Spec) -> None:
    r = fake(s)
    first = run("deploy", deploy_args(s, r), workdir=tmp_path)
    second = run("deploy", deploy_args(s, r), workdir=tmp_path)
    assert second["ok"] and provisions(r) == 1
    assert second["data"]["handle"]["created_at"] == first["data"]["handle"]["created_at"]
    run("deploy", deploy_args(s, r, config={**s.cfg, "ram_mb": s.cfg["ram_mb"] * 2}), workdir=tmp_path)
    assert provisions(r) == 2


@both
def test_dry_run_never_touches_runner(tmp_path, s: Spec) -> None:
    r = fake(s)
    env = run("deploy", deploy_args(s, r, dry_run=True), workdir=tmp_path)
    assert env["ok"] and env["data"]["dry_run"] is True
    assert f"would provision VM {s.cfg['vm_name']!r} ({s.cfg['guest']}) via {s.orch}" in env["data"]["warnings"][0]
    assert r.calls == [] and not (tmp_path / s.orch).exists()


@both
def test_default_guest_applies_when_omitted(tmp_path, s: Spec) -> None:
    r = fake(s)
    env = run("deploy", deploy_args(s, r, config={"vm_name": "vm1"}), workdir=tmp_path)
    assert env["ok"] and r.envs[0]["GUEST"] == s.default_guest
    assert json.loads((tmp_path / s.orch / s.target / "state.json").read_text())["guest"] == s.default_guest


@both
def test_default_workdir_is_stable_repo_state_dir(s: Spec) -> None:
    env = run("deploy", deploy_args(s, fake(s), dry_run=True))
    assert env["data"]["handle"]["id"] == str(ROOT / "target" / "devenv" / s.orch / s.target)


@both
def test_provision_failure_is_dependency_fault_and_leaves_nothing(tmp_path, s: Spec) -> None:
    r = fake(s, lambda argv: RunResult(3, "", "backend: no space"))
    env = run("deploy", deploy_args(s, r), workdir=tmp_path)
    assert env["error"]["code"] == "dependency_fault" and "no space" in env["error"]["message"]
    assert not (tmp_path / s.orch / s.target).exists()


@both
def test_missing_tool_root_is_missing_tool(tmp_path, monkeypatch, s: Spec) -> None:
    monkeypatch.delenv(ENV_LIN_ROOT, raising=False)
    monkeypatch.delenv(ENV_WIN_ROOT, raising=False)
    args = deploy_args(s, fake(s))
    del args["_tool_root"]
    env = run("deploy", args, workdir=tmp_path)
    assert env["error"]["code"] == "missing_tool" and ENV_WIN_ROOT in env["error"]["message"]
    assert not (tmp_path / s.orch).exists()


@both
def test_tool_root_comes_from_win_devvm_env(tmp_path, monkeypatch, s: Spec) -> None:
    monkeypatch.setenv(ENV_LIN_ROOT, "/fake/lin-devvm")  # must be ignored: both use the win-devvm root
    monkeypatch.setenv(ENV_WIN_ROOT, "/opt/win-devvm/")
    r = fake(s)
    args = deploy_args(s, r)
    del args["_tool_root"]
    assert run("deploy", args, workdir=tmp_path)["ok"]
    assert r.calls[0] == ["/opt/win-devvm/provision.sh"]


@both
@pytest.mark.parametrize("host_id", ["linux-farm-01", "apple-ws-01"])
def test_rejects_non_local_host(tmp_path, s: Spec, host_id) -> None:
    r = fake(s)
    env = run("deploy", deploy_args(s, r, host_id=host_id), workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "host_id"
    assert r.calls == []


@pytest.mark.parametrize(
    ("s", "plat", "family"),
    [(s, p, f) for s in SPECS for p, f in zip(s.foreign, s.foreign_family, strict=True)],
    ids=[f"{s.orch}-on-{p}" for s in SPECS for p in s.foreign],
)
def test_unsupported_platform_is_refused_before_anything_runs(tmp_path, s: Spec, plat, family) -> None:
    r = fake(s)
    handle = {"orchestrator": s.orch, "target_id": s.target, "host_id": "local",
              "id": str(tmp_path / s.orch / s.target), "created_at": "2026-01-01T00:00:00Z"}
    calls = [
        ("deploy", deploy_args(s, r, _platform=plat)),
        ("deploy", deploy_args(s, r, _platform=plat, dry_run=True)),
        ("manage.status", {"handle": handle, **hook(s, r), "_platform": plat}),
        ("manage.destroy", {"handle": handle, **hook(s, r), "_platform": plat, "force": True}),
    ]
    for name, args in calls:
        env = run(name, args, workdir=tmp_path)
        assert env["error"]["code"] == "unsupported_platform" and env["exit_code"] == 6, name
        assert f"this machine is {family}" in env["error"]["message"]
    assert r.calls == [] and not (tmp_path / s.orch).exists()


@pytest.mark.parametrize("plat", ["linux", "darwin"])
def test_qemu_bsd_runs_on_linux_and_darwin(tmp_path, plat) -> None:
    r = fake(QEMU_BSD)
    env = run("deploy", deploy_args(QEMU_BSD, r, _platform=plat), workdir=tmp_path)
    assert env["ok"] and provisions(r) == 1


@both
@pytest.mark.parametrize("bad", [
    {"config": {"guest": "freebsd"}},
    {"config": {"vm_name": "Bad_Name"}},
    {"config": {"vm_name": "vm1", "ram_mb": "lots"}},
    {"config": {"vm_name": "vm1", "prlctl_args": "--foo"}},
    {"config": {"vm_name": "vm1", "guest": "free bsd"}},
    {"artifact": {"kind": "vm_image", "name": "x", "version": "1", "digest": "md5:abc"}},
    {"target_id": "../etc"},
], ids=["no-vm-name", "bad-vm-name", "ram-not-int", "unknown-key", "bad-guest", "bad-digest", "bad-target"])
def test_invalid_input(tmp_path, s: Spec, bad) -> None:
    r = fake(s)
    env = run("deploy", {**deploy_args(s, r), **bad}, workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input"
    assert r.calls == [] and not (tmp_path / s.orch).exists()


@both
def test_handle_outside_state_dir_is_refused(tmp_path, s: Spec) -> None:
    wd = tmp_path / "wd"
    victim = tmp_path / "elsewhere" / s.orch / s.target
    # another orchestrator's state dir under the same workdir must not be reachable either
    sibling = wd / "libvirt" / s.target
    for d in (victim, sibling):
        d.mkdir(parents=True)
        (d / "state.json").write_text(json.dumps({"vm_name": "vm1"}))
    base = {"orchestrator": s.orch, "target_id": s.target, "host_id": "local",
            "created_at": "2026-01-01T00:00:00Z"}
    r = fake(s)
    for bad_id in (victim, sibling):
        handle = {**base, "id": str(bad_id)}
        for cmd in ("manage.status", "manage.destroy"):
            env = run(cmd, {"handle": handle, **hook(s, r), "force": True}, workdir=wd)
            assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "handle.id"
    traversal = {**base, "id": str(wd / s.orch / ".." / ".." / "elsewhere" / s.orch / s.target)}
    assert run("manage.destroy", {"handle": traversal, **hook(s, r)}, workdir=wd)["error"]["code"] == "invalid_input"
    assert r.calls == []
    assert (victim / "state.json").exists() and (sibling / "state.json").exists()
