"""Provisioner surface parity: dispatch, MCP, and CLI (dry-run against fixture inventory)."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.surfaces.cli import app
from devenv.orchestrators.runner import RunResult
from devenv.surfaces.mcp_server import call_tool

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
HOST_LOCAL = "linux-farm-01"
HOST_REMOTE = "linux-rolling-01"

_TIMING_KEYS = frozenset({"started_at", "finished_at"})


def _strip_timing(env: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(env)
    for k in _TIMING_KEYS:
        out.pop(k, None)
    return out


def _assert_envelopes_aligned(*envs: dict[str, Any]) -> None:
    for env in envs:
        validate_envelope(env)
    codes = {e["exit_code"] for e in envs}
    oks = {e["ok"] for e in envs}
    assert len(codes) == 1, f"exit_code mismatch: {codes}"
    assert len(oks) == 1, f"ok mismatch: {oks}"
    datas = {json.dumps(_strip_timing(e).get("data"), sort_keys=True) for e in envs}
    assert len(datas) == 1, "data mismatch across surfaces"


def _provision_plan_signature(data: dict[str, Any]) -> tuple[Any, ...]:
    stack = tuple(data.get("stack") or [])
    comps = tuple(c.get("id") for c in (data.get("components") or []) if isinstance(c, dict))
    return (stack, comps)


@dataclass(frozen=True)
class ProvisionParityCase:
    id: str
    host_id: str
    dry_run: bool
    stack: list[str] | None
    cli_argv: list[str]


PROVISION_PARITY_CASES: tuple[ProvisionParityCase, ...] = (
    ProvisionParityCase(
        "provision.host.dry_run.default_stack",
        HOST_LOCAL,
        True,
        None,
        ["provision", "host", "--host", HOST_LOCAL, "--dry-run"],
    ),
    ProvisionParityCase(
        "provision.host.dry_run.explicit_stack",
        HOST_LOCAL,
        True,
        ["rust", "python"],
        ["provision", "host", "--host", HOST_LOCAL, "--stack", "rust,python", "--dry-run"],
    ),
)


@pytest.mark.parametrize("case", PROVISION_PARITY_CASES, ids=[c.id for c in PROVISION_PARITY_CASES])
def test_provision_surface_parity(case: ProvisionParityCase) -> None:
    args: dict[str, Any] = {"host_id": case.host_id, "dry_run": case.dry_run}
    if case.stack is not None:
        args["stack"] = case.stack

    core = dispatch(Command("provision.host", args), root=ROOT, local_path=FIXTURE)
    mcp = call_tool("devenv_provision_host", args, root=ROOT, local_path=FIXTURE)
    runner = CliRunner()
    cli_rc, cli = _run_cli(runner, case.cli_argv)

    _assert_envelopes_aligned(core, mcp, cli)
    assert core["exit_code"] == cli_rc
    assert core.get("command") == "provision host"
    assert core["ok"] is True
    data = core.get("data") or {}
    assert data.get("dry_run") is True
    assert data.get("host_id") == case.host_id
    assert _provision_plan_signature(data) == _provision_plan_signature(mcp.get("data") or {})


def _run_cli(runner: CliRunner, argv: list[str]) -> tuple[int, dict[str, Any]]:
    full = ["--json", "--local", str(FIXTURE), *argv]
    r = runner.invoke(app, full)
    env = json.loads(r.stdout)
    assert r.exit_code == env["exit_code"], (r.exit_code, env.get("exit_code"), r.stdout)
    return r.exit_code, env


class _PlanOnlyRunner:
    """RemoteRunner stub: fake distro detect + probes; no install argv on dry-run."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], *, timeout_s: int = 600) -> RunResult:
        self.calls.append(list(argv))
        script = argv[-1] if argv else ""
        if "os-release" in script:
            return RunResult(0, "ubuntu|debian\n", "")
        return RunResult(0, "", "")

    def which_remote(self, tool: str) -> str | None:
        return None


def test_provision_dispatch_injected_runner_dry_run() -> None:
    runner = _PlanOnlyRunner()

    env = dispatch(
        Command(
            "provision.host",
            {"host_id": HOST_REMOTE, "dry_run": True, "_runner": runner},
        ),
        root=ROOT,
        local_path=FIXTURE,
    )
    validate_envelope(env)
    assert env["ok"] is True, env
    data = env.get("data") or {}
    assert data.get("host_id") == HOST_REMOTE
    assert data.get("dry_run") is True
    assert all("rustup" not in " ".join(c) for c in runner.calls), "dry-run must not run installers"

    mcp = call_tool(
        "devenv_provision_host",
        {"host_id": HOST_LOCAL, "dry_run": True},
        root=ROOT,
        local_path=FIXTURE,
    )
    assert mcp["ok"] is True
    assert data.get("stack") == (mcp.get("data") or {}).get("stack")