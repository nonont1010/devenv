"""TC-22: identical envelopes across core dispatch, MCP tools, and CLI (--json)."""

from __future__ import annotations

import copy
import json
import sys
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
        "deploy.cvm_not_dispatchable",
        "deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "cvm",
         "dry_run": True},
        "devenv_deploy",
        {"target_id": "linux.amd64.docker", "artifact": _OCI_ART, "orchestrator": "cvm",
         "dry_run": True},
        ["deploy", "--target", "linux.amd64.docker", "--artifact", _OCI_ART["uri"],
         "--kind", "oci_image", "--name", _OCI_ART["name"], "--version", _OCI_ART["version"],
         "--digest", _OCI_ART["digest"], "--orchestrator", "cvm", "--dry-run"],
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


def _vm_art(name: str) -> dict[str, str]:
    return {"kind": "vm_image", "name": name, "version": "1.0.0", "digest": "sha256:" + "0" * 64,
            "uri": f"https://images.invalid/{name}-1.0.0.qcow2"}


def _assert_vm_dry_run_parity(orch: str, target: str, art: dict[str, str], cfg: dict[str, Any],
                              platforms: tuple[str, ...]) -> None:
    """VM facades only run where the driver says so: every surface must agree either way."""
    core_args = {"target_id": target, "artifact": art, "orchestrator": orch, "config": cfg, "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", target, "--artifact", art["uri"], "--kind", "vm_image",
                        "--name", art["name"], "--version", art["version"], "--digest", art["digest"],
                        "--orchestrator", orch, "--config-json", json.dumps(cfg), "--dry-run"])
    state_dir = str(ROOT / "target" / "devenv" / orch / target)
    supported = sys.platform.startswith(platforms)
    for env in (core, mcp, cli):
        validate_envelope(env)
        if supported:
            assert env["ok"] and env["data"]["dry_run"] is True
            h = env["data"]["handle"]
            assert (h["orchestrator"], h["host_id"], h["id"]) == (orch, "local", state_dir)
            assert env["data"]["endpoints"] == {"vm_name": cfg["vm_name"], "state_dir": state_dir}
        else:
            assert not env["ok"] and env["exit_code"] == 6
            assert env["error"]["code"] == "unsupported_platform"
    assert not Path(state_dir).exists()


def test_libvirt_dry_run_same_shape_across_surfaces() -> None:
    _assert_vm_dry_run_parity("libvirt", "linux.dev", _vm_art("ubuntu-base"),
                              {"vm_name": "dev1", "guest": "ubuntu", "ram_mb": 4096}, ("linux",))


def test_parallels_dry_run_same_shape_across_surfaces() -> None:
    _assert_vm_dry_run_parity("parallels", "windows.dev", _vm_art("windows11-base"),
                              {"vm_name": "win1", "guest": "windows11", "ram_mb": 8192}, ("darwin",))


def test_qemu_bsd_dry_run_same_shape_across_surfaces() -> None:
    _assert_vm_dry_run_parity("qemu_bsd", "freebsd.dev", _vm_art("freebsd-base"),
                              {"vm_name": "bsd1", "guest": "freebsd", "ram_mb": 2048}, ("linux", "darwin"))


def test_tart_dry_run_same_shape_across_surfaces() -> None:
    art, cfg = _vm_art("macos-base"), {"vm_name": "mac1", "ram_mb": 4096}
    core_args = {"target_id": "darwin.dev", "artifact": art, "orchestrator": "tart", "config": cfg, "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", "darwin.dev", "--artifact", art["uri"], "--kind", "vm_image",
                        "--name", art["name"], "--version", art["version"], "--digest", art["digest"],
                        "--orchestrator", "tart", "--config-json", json.dumps(cfg), "--dry-run"])
    for env in (core, mcp, cli):
        validate_envelope(env)
        if sys.platform == "darwin":
            assert env["ok"] and env["data"]["endpoints"] == {"vm": "mac1"}
        else:
            assert env["exit_code"] == 6 and env["error"]["code"] == "unsupported_platform"
    assert not (ROOT / "target" / "devenv" / "tart" / "darwin.dev").exists()


def test_proxmox_dry_run_same_shape_across_surfaces() -> None:
    art, cfg = _vm_art("linux-base"), {"cores": 2, "memory_mb": 2048}
    core_args = {"target_id": "linux.dev", "artifact": art, "orchestrator": "proxmox", "config": cfg, "dry_run": True}
    core = run_core("deploy", core_args)
    mcp = run_mcp("devenv_deploy", core_args)
    _rc, cli = run_cli(["deploy", "--target", "linux.dev", "--artifact", art["uri"], "--kind", "vm_image",
                        "--name", art["name"], "--version", art["version"], "--digest", art["digest"],
                        "--orchestrator", "proxmox", "--config-json", json.dumps(cfg), "--dry-run"])
    for env in (core, mcp, cli):
        validate_envelope(env)
        if sys.platform.startswith("linux"):
            assert env["ok"] and any("scaffold" in w for w in env["warnings"])
        else:
            assert env["exit_code"] == 6 and env["error"]["code"] == "unsupported_platform"
    assert not (ROOT / "target" / "devenv" / "proxmox" / "linux.dev").exists()


def test_platform_hook_is_not_reachable_from_mcp() -> None:
    # ``_platform`` is a core test seam; MCP drops underscore keys, so a caller cannot use it
    # to talk a darwin-only driver into running elsewhere (or to break a supported one).
    args = {"target_id": "windows.dev", "artifact": _vm_art("windows11-base"), "orchestrator": "parallels",
            "config": {"vm_name": "win1"}, "dry_run": True}
    plain = run_mcp("devenv_deploy", args)
    for forged in ("darwin", "linux"):
        env = run_mcp("devenv_deploy", {**args, "_platform": forged})
        assert (env["ok"], env["exit_code"]) == (plain["ok"], plain["exit_code"])
        assert env.get("error", {}).get("code") == plain.get("error", {}).get("code")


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