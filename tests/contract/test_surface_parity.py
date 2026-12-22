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
_OCI_ART = {"kind": "oci_image", "name": "example/app", "version": "1.0.0",
            "digest": "sha256:" + "a" * 64, "uri": "oci://registry.invalid/example/app:1.0.0"}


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
    ParityCase(
        "deploy.docker_remote_host_rejected",
        "deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "docker",
         "host_id": "linux-farm-01", "dry_run": True},
        "devenv_deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "docker",
         "host_id": "linux-farm-01", "dry_run": True},
        ["deploy", "--target", "linux.amd64.docker", "--artifact", _OCI_ART["uri"],
         "--kind", "oci_image", "--name", _OCI_ART["name"], "--version", _OCI_ART["version"],
         "--digest", _OCI_ART["digest"], "--orchestrator", "docker", "--host", "linux-farm-01",
         "--dry-run"],
    ),
    ParityCase(
        "deploy.parallels_not_dispatchable",
        "deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "parallels",
         "dry_run": True},
        "devenv_deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "parallels",
         "dry_run": True},
        ["deploy", "--target", "linux.amd64.docker", "--artifact", _OCI_ART["uri"],
         "--kind", "oci_image", "--name", _OCI_ART["name"], "--version", _OCI_ART["version"],
         "--digest", _OCI_ART["digest"], "--orchestrator", "parallels", "--dry-run"],
    ),
)


def test_docker_dry_run_same_shape_across_surfaces() -> None:
    core_args = {"target_id": "web", "artifact": _OCI_ART, "orchestrator": "docker",
                 "config": {"ports": {"8080": "18080"}, "env": {"MODE": "test"}}, "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", "web", "--artifact", _OCI_ART["uri"],
                        "--kind", "oci_image", "--name", _OCI_ART["name"],
                        "--version", _OCI_ART["version"], "--digest", _OCI_ART["digest"],
                        "--orchestrator", "docker", "--port", "8080:18080", "--env", "MODE=test",
                        "--dry-run"])
    for env in (core, mcp, cli):
        validate_envelope(env)
        assert env["ok"] and env["data"]["dry_run"] is True
        h = env["data"]["handle"]
        assert (h["orchestrator"], h["host_id"], h["id"]) == ("docker", "local", "devenv-local-web")
        assert env["data"]["endpoints"] == {"tcp/8080": "127.0.0.1:18080"}
        assert "-p 127.0.0.1:18080:8080" in env["data"]["warnings"][0]


def test_libvirt_dry_run_same_shape_across_surfaces() -> None:
    art = {"kind": "vm_image", "name": "ubuntu-base", "version": "1.0.0", "digest": "sha256:" + "0" * 64,
           "uri": "https://images.invalid/ubuntu-base-1.0.0.qcow2"}
    cfg = {"vm_name": "dev1", "guest": "ubuntu", "ram_mb": 4096}
    core_args = {"target_id": "linux.dev", "artifact": art, "orchestrator": "libvirt", "config": cfg,
                 "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", "linux.dev", "--artifact", art["uri"], "--kind", "vm_image",
                        "--name", art["name"], "--version", art["version"], "--digest", art["digest"],
                        "--orchestrator", "libvirt", "--config-json", json.dumps(cfg), "--dry-run"])
    state_dir = str(ROOT / "target" / "devenv" / "libvirt" / "linux.dev")
    for env in (core, mcp, cli):
        validate_envelope(env)
        assert env["ok"] and env["data"]["dry_run"] is True
        h = env["data"]["handle"]
        assert (h["orchestrator"], h["host_id"], h["id"]) == ("libvirt", "local", state_dir)
        assert env["data"]["endpoints"] == {"vm_name": "dev1", "state_dir": state_dir}
    assert not Path(state_dir).exists()


def test_kubernetes_dry_run_same_shape_across_surfaces() -> None:
    cfg = {"namespace": "dev", "name": "web", "context": "kind-lab"}
    core_args = {"target_id": "web.dev", "artifact": _OCI_ART, "orchestrator": "kubernetes", "config": cfg,
                 "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", "web.dev", "--artifact", _OCI_ART["uri"], "--kind", "oci_image",
                        "--name", _OCI_ART["name"], "--version", _OCI_ART["version"],
                        "--digest", _OCI_ART["digest"], "--orchestrator", "kubernetes",
                        "--config-json", json.dumps(cfg), "--dry-run"])
    state_dir = str(ROOT / "target" / "devenv" / "kubernetes" / "web.dev")
    for env in (core, mcp, cli):
        validate_envelope(env)
        assert env["ok"] and env["data"]["dry_run"] is True
        h = env["data"]["handle"]
        assert (h["orchestrator"], h["host_id"], h["id"]) == ("kubernetes", "local", state_dir)
        assert env["data"]["endpoints"] == {"namespace": "dev", "deployment": "web"}
        assert "kubectl create deployment web" in env["data"]["warnings"][0]
    assert not Path(state_dir).exists()


@pytest.mark.parametrize("case", PARITY_CASES, ids=[c.id for c in PARITY_CASES])
def test_surface_parity(case: ParityCase) -> None:
    core = run_core(case.core_name, case.core_args)
    mcp = run_mcp(case.mcp_tool, case.mcp_args)
    _cli_rc, cli = run_cli(case.cli_argv)
    _assert_envelopes_aligned(core, mcp, cli)
    assert core["exit_code"] == _cli_rc