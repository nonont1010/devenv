"""deploy / manage dispatch through the kubernetes orchestrator (FakeRunner, no cluster)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ART = {"kind": "oci_image", "name": "example/app", "version": "1.0.0", "digest": "sha256:" + "c" * 64,
       "uri": "oci://registry.invalid/example/app:1.0.0"}
CFG = {"namespace": "dev", "name": "web", "replicas": 2, "context": "kind-lab"}


def run(name, args=None, **kw):
    env = dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, **kw)
    validate_envelope(env)
    return env


READY = '{"spec": {"replicas": 1}, "status": {"readyReplicas": 1}}'


def fake(handler=None) -> FakeRunner:
    default = lambda argv: RunResult(0, READY if "get" in argv else "ok", "")
    return FakeRunner(handler or default, tools={"kubectl"})


def deploy_args(runner, **extra):
    return {"target_id": "web.dev", "artifact": ART, "orchestrator": "kubernetes", "config": CFG,
            "_runner": runner, **extra}


def verbs(r: FakeRunner) -> list[str]:
    return [next(a for a in c[1:] if not a.startswith("--context=")) for c in r.calls]


def test_kubernetes_deploy_status_destroy_roundtrip(tmp_path) -> None:
    r = fake()
    env = run("deploy", deploy_args(r), workdir=tmp_path)
    assert env["ok"] and env["host"] == "local"
    handle = env["data"]["handle"]
    state = tmp_path / "kubernetes" / "web.dev"
    assert handle["orchestrator"] == "kubernetes" and handle["id"] == str(state.resolve())
    assert env["data"]["endpoints"] == {"namespace": "dev", "deployment": "web"}
    assert r.calls == [["kubectl", "--context=kind-lab", "create", "deployment", "web",
                        "--image=registry.invalid/example/app:1.0.0", "--replicas=2", "-n", "dev"]]
    marker = json.loads((state / "state.json").read_text())
    assert marker["context"] == "kind-lab" and marker["artifact_digest"] == ART["digest"]

    hook = {"_runner": r}
    st = run("manage.status", {"handle": handle, **hook}, workdir=tmp_path)
    assert st["ok"] and st["data"]["phase"] == "running" and st["data"]["healthy"] is True

    for _ in range(2):  # idempotent
        d = run("manage.destroy", {"handle": handle, **hook}, workdir=tmp_path)
        assert d["ok"] and d["data"]["destroyed"] is True
    assert not state.exists()
    assert r.calls[-1] == ["kubectl", "--context=kind-lab", "delete", "deployment", "web", "-n", "dev",
                           "--ignore-not-found"]
    assert verbs(r) == ["create", "get", "delete"]
    st = run("manage.status", {"handle": handle, **hook}, workdir=tmp_path)
    assert st["data"]["phase"] == "stopped" and st["data"]["healthy"] is False


def test_kubernetes_without_context_uses_kubeconfig_default(tmp_path) -> None:
    r = fake()
    cfg = {k: v for k, v in CFG.items() if k != "context"}
    assert run("deploy", deploy_args(r, config=cfg), workdir=tmp_path)["ok"]
    assert r.calls[0][:3] == ["kubectl", "create", "deployment"]


def test_kubernetes_redeploy_same_config_is_noop(tmp_path) -> None:
    r = fake()
    first = run("deploy", deploy_args(r), workdir=tmp_path)
    second = run("deploy", deploy_args(r), workdir=tmp_path)
    assert second["ok"] and verbs(r) == ["create"]
    assert second["data"]["handle"]["created_at"] == first["data"]["handle"]["created_at"]
    run("deploy", deploy_args(r, config={**CFG, "replicas": 3}), workdir=tmp_path)
    assert verbs(r) == ["create", "delete", "create"]


def test_kubernetes_dry_run_never_touches_runner(tmp_path) -> None:
    r = fake()
    env = run("deploy", deploy_args(r, dry_run=True), workdir=tmp_path)
    assert env["ok"] and env["data"]["dry_run"] is True
    assert "would run: kubectl create deployment web" in env["data"]["warnings"][0]
    assert r.calls == [] and not (tmp_path / "kubernetes").exists()


def test_kubernetes_default_workdir_is_stable_repo_state_dir() -> None:
    env = run("deploy", deploy_args(fake(), dry_run=True))
    assert env["data"]["handle"]["id"] == str(ROOT / "target" / "devenv" / "kubernetes" / "web.dev")


def test_kubernetes_apply_failure_is_dependency_fault_and_leaves_nothing(tmp_path) -> None:
    r = fake(lambda argv: RunResult(1, "", "error: context \"kind-lab\" does not exist"))
    env = run("deploy", deploy_args(r), workdir=tmp_path)
    assert env["error"]["code"] == "dependency_fault" and "does not exist" in env["error"]["message"]
    assert not (tmp_path / "kubernetes" / "web.dev").exists()


def test_kubernetes_missing_kubectl_is_missing_tool(tmp_path) -> None:
    r = FakeRunner(lambda argv: RunResult(0, "", ""), tools=set())
    env = run("deploy", deploy_args(r), workdir=tmp_path)
    assert env["error"]["code"] == "missing_tool" and "kubectl" in env["error"]["message"]


@pytest.mark.parametrize("host_id", ["linux-farm-01", "kind-lab"])
def test_kubernetes_rejects_non_local_host(tmp_path, host_id) -> None:
    r = fake()
    env = run("deploy", deploy_args(r, host_id=host_id), workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "host_id"
    assert r.calls == []


@pytest.mark.parametrize("bad", [
    {"config": {**CFG, "context": "--kubeconfig=/etc/shadow"}},
    {"config": {**CFG, "context": ""}},
    {"config": {**CFG, "namespace": "Bad_NS"}},
    {"config": {**CFG, "replicas": -1}},
    {"config": {**CFG, "kubeconfig": "/home/x/.kube/config"}},
    {"config": {**CFG, "manifest": "../outside.yaml"}},
    {"target_id": "../etc"},
])
def test_kubernetes_invalid_input(tmp_path, bad) -> None:
    r = fake()
    env = run("deploy", {**deploy_args(r), **bad}, workdir=tmp_path)
    assert env["error"]["code"] == "invalid_input"
    assert r.calls == []


def test_kubernetes_handle_outside_state_dir_is_refused(tmp_path) -> None:
    victim = tmp_path / "elsewhere" / "kubernetes" / "web.dev"
    victim.mkdir(parents=True)
    (victim / "state.json").write_text(json.dumps({"namespace": "dev", "name": "web"}))
    handle = {"orchestrator": "kubernetes", "target_id": "web.dev", "host_id": "local",
              "id": str(victim), "created_at": "2026-01-01T00:00:00Z"}
    r = fake()
    wd = tmp_path / "wd"
    for cmd in ("manage.status", "manage.destroy"):
        env = run(cmd, {"handle": handle, "_runner": r, "force": True}, workdir=wd)
        assert env["error"]["code"] == "invalid_input" and env["error"]["path"] == "handle.id"
    assert r.calls == [] and (victim / "state.json").exists()
