"""deploy / manage dispatch through cvm and iacforge (FakeRunner, simulated linux).

The argv assertions mirror the real CLIs: ``cvm [OPTIONS] -- TASK`` and
``iacforge apply|destroy [--yes] [--engine E] SPEC``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
DIGEST = "sha256:" + "0" * 64


def run(name, args, workdir, runner):
    args = {**args, "_runner": runner, "_platform": "linux"}
    env = dispatch(Command(name, args), root=ROOT, local_path=FIXTURE, workdir=workdir)
    validate_envelope(env)
    return env


def deploy(workdir, runner, orch, config, **extra):
    art = {"kind": "file", "name": "x", "version": "1", "digest": DIGEST}
    args = {"target_id": "t1", "artifact": art, "orchestrator": orch, "config": config, **extra}
    return run("deploy", args, workdir, runner)


def fake(tool: str, rc: int = 0, stderr: str = "") -> FakeRunner:
    return FakeRunner(lambda argv: RunResult(rc, "", stderr), tools={tool})


@pytest.fixture(autouse=True)
def _no_tool_overrides(monkeypatch):
    monkeypatch.delenv("DEVENV_CVM_ROOT", raising=False)
    monkeypatch.delenv("DEVENV_IACFORGE_ROOT", raising=False)


@pytest.fixture
def stack(tmp_path) -> Path:
    p = tmp_path / "stack.yaml"
    p.write_text("apiVersion: iacforge/v1\n")
    return p


@pytest.mark.parametrize("task", ["fix the tests", "delete", "--network=unrestricted"])
def test_cvm_task_is_never_a_subcommand_or_option(tmp_path, task) -> None:
    r = fake("cvm")
    assert deploy(tmp_path, r, "cvm", {"task": task, "backend": "docker"})["ok"]
    assert r.calls[0][1:] == ["--backend", "docker", "--", task]


def test_cvm_roundtrip(tmp_path) -> None:
    r = fake("cvm")
    handle = deploy(tmp_path, r, "cvm", {"task": "t"})["data"]["handle"]
    data = run("manage.status", {"handle": handle}, tmp_path, r)["data"]
    assert (data["phase"], data["healthy"]) == ("stopped", True)
    assert run("manage.destroy", {"handle": handle}, tmp_path, r)["ok"]
    assert len(r.calls) == 1


def test_iacforge_apply_and_destroy_use_the_same_engine(tmp_path, stack) -> None:
    r = fake("iacforge")
    handle = deploy(tmp_path, r, "iacforge", {"stack": str(stack), "engine": "pulumi"})["data"]["handle"]
    assert run("manage.destroy", {"handle": handle}, tmp_path, r)["ok"]
    assert [c[1:] for c in r.calls] == [[v, "--yes", "--engine", "pulumi", "stack.yaml"] for v in ("apply", "destroy")]


def test_iacforge_rejects_provider_key(tmp_path, stack) -> None:
    r = fake("iacforge")
    env = deploy(tmp_path, r, "iacforge", {"stack": str(stack), "provider": "local"})
    assert env["error"]["code"] == "invalid_input" and r.calls == []


def test_iacforge_failed_destroy_keeps_state(tmp_path, stack) -> None:
    handle = deploy(tmp_path, fake("iacforge"), "iacforge", {"stack": str(stack)})["data"]["handle"]
    r = fake("iacforge", 1, "error: required tool not found: tofu")
    assert run("manage.destroy", {"handle": handle}, tmp_path, r)["error"]["code"] == "dependency_fault"
    assert (Path(handle["id"]) / "state.json").is_file()
    assert run("manage.destroy", {"handle": handle, "force": True}, tmp_path, r)["ok"]


def test_iacforge_changed_stack_requires_destroy(tmp_path, stack) -> None:
    r = fake("iacforge")
    deploy(tmp_path, r, "iacforge", {"stack": str(stack)})
    other = tmp_path / "other.yaml"
    other.write_text(stack.read_text())
    env = deploy(tmp_path, r, "iacforge", {"stack": str(other)})
    assert env["error"]["code"] == "invalid_input" and len(r.calls) == 1


@pytest.mark.parametrize("orch", ["cvm", "iacforge"])
def test_local_host_only(tmp_path, orch) -> None:
    r = fake(orch)
    assert deploy(tmp_path, r, orch, {}, host_id="linux-farm-01")["error"]["path"] == "host_id"
    assert r.calls == []
