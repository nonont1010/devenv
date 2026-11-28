"""TC-22: identical envelopes across core dispatch, MCP tools, and CLI (--json)."""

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
from devenv.surfaces.mcp_server import call_tool

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"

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
    if not envs[0]["ok"]:
        err_codes = {e.get("error", {}).get("code") for e in envs}
        assert len(err_codes) == 1 and None not in err_codes, f"error.code mismatch: {err_codes}"


def run_core(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    return dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE)


def run_mcp(tool: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return call_tool(tool, arguments or {}, root=ROOT, local_path=FIXTURE)


def run_cli(cli_argv: list[str]) -> tuple[int, dict[str, Any]]:
    argv = ["--json", "--local", str(FIXTURE), *cli_argv]
    r = CliRunner().invoke(app, argv)
    env = json.loads(r.stdout)
    assert r.exit_code == env["exit_code"], (r.exit_code, env.get("exit_code"), r.stdout)
    return r.exit_code, env


@dataclass(frozen=True)
class ParityCase:
    id: str
    core_name: str
    core_args: dict[str, Any]
    mcp_tool: str
    mcp_args: dict[str, Any]
    cli_argv: list[str]


PARITY_CASES: tuple[ParityCase, ...] = (
    ParityCase(
        "hosts.list",
        "hosts.list",
        {},
        "devenv_hosts_list",
        {},
        ["hosts", "list"],
    ),
    ParityCase(
        "targets.list",
        "targets.list",
        {},
        "devenv_targets_list",
        {},
        ["targets", "list"],
    ),
    ParityCase(
        "targets.show_linux.amd64.docker",
        "targets.show",
        {"target_id": "linux.amd64.docker"},
        "devenv_targets_show",
        {"target_id": "linux.amd64.docker"},
        ["targets", "show", "linux.amd64.docker"],
    ),
    ParityCase(
        "orchestrators.list",
        "orchestrators.list",
        {},
        "devenv_orchestrators_list",
        {},
        ["orchestrators", "list"],
    ),
    ParityCase(
        "guests.list",
        "guests.list",
        {},
        "devenv_guests_list",
        {},
        ["guests", "list"],
    ),
    ParityCase(
        "doctor",
        "doctor",
        {},
        "devenv_doctor",
        {},
        ["doctor"],
    ),
    ParityCase(
        "targets.show_unknown",
        "targets.show",
        {"target_id": "nope.not.a.target"},
        "devenv_targets_show",
        {"target_id": "nope.not.a.target"},
        ["targets", "show", "nope.not.a.target"],
    ),
)


@pytest.mark.parametrize("case", PARITY_CASES, ids=[c.id for c in PARITY_CASES])
def test_surface_parity(case: ParityCase) -> None:
    core = run_core(case.core_name, case.core_args)
    mcp = run_mcp(case.mcp_tool, case.mcp_args)
    _cli_rc, cli = run_cli(case.cli_argv)
    _assert_envelopes_aligned(core, mcp, cli)
    assert core["exit_code"] == _cli_rc