"""libvirt driver: facade over the sibling ``lin-devvm`` / ``win-devvm`` CLIs.

Local imperative convenience (beta). For durable VM infra defined as Stack
YAML, prefer iacforge via the ``iacforge`` orchestrator driver (ADR 0001).

It does not reimplement a hypervisor. State lives under
``<workdir>/libvirt/<target_id>/`` (``state.json`` marker + ``events.log``); the VM
itself is provisioned by the external scripts through an injectable ``Runner``.

Tool roots (absolute script paths, never PATH lookups):

* linux guests   -> ``tool_root`` ctor arg or ``DEVENV_LIN_DEVVM_ROOT``
* windows guests -> ``tool_root`` ctor arg or ``DEVENV_WIN_DEVVM_ROOT``
  (``config.guest`` starting with ``windows`` or ``config.guest_driver == "windows"``)

Health is derived from the ``state.json`` marker (the facade's own record of a
successful provision); the backend's ``vm.sh status`` output is attached to
``DeploymentStatus.raw`` best-effort only.

:class:`VmFacadeDriver` is shared with the ``parallels`` and ``qemu_bsd`` drivers.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .runner import FakeRunner, Runner, RunResult, SubprocessRunner
from .types import (
    ArtifactRef,
    ConfigError,
    DeploymentHandle,
    DeploymentStatus,
    DeployRequest,
    DeployResult,
    ExecResult,
    HostRecord,
    MissingToolError,
    OrchestratorError,
    PathConfinementError,
    check_config_keys,
    config_digest,
    now_rfc3339,
)

_VM_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_ALLOWED_CONFIG = frozenset({"vm_name", "guest", "role", "ram_mb", "vcpus", "disk_gb", "force", "guest_driver"})
_KINDS = frozenset({"file", "vm_image", "oci_image"})
_MARKER = "state.json"
_PROVISION_TIMEOUT_S = 3600
_CMD_TIMEOUT_S = 300
ENV_LIN_ROOT = "DEVENV_LIN_DEVVM_ROOT"
ENV_WIN_ROOT = "DEVENV_WIN_DEVVM_ROOT"


# virsh ``domstate`` and prlctl ``State:`` words
_VM_STATES = {
    "running": ("running", True), "idle": ("running", True),
    "shut off": ("stopped", False), "stopped": ("stopped", False), "in shutdown": ("stopped", False),
    "paused": ("degraded", False), "suspended": ("stopped", False), "pmsuspended": ("stopped", False),
    "crashed": ("failed", False),
}


def _pos_int(cfg: Mapping[str, Any], key: str, default: int, driver: str) -> int:
    v = cfg.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise ConfigError(f"{driver}: {key} must be a positive integer")
    return v


class VmFacadeDriver:
    """Shared facade logic. Subclasses set the class attributes below."""

    name = ""
    maturity = "beta"
    platforms: frozenset[str] = frozenset()
    required_tools: frozenset[str] = frozenset()
    target_kinds = frozenset({"vm"})

    default_guest = "ubuntu"
    hypervisor = "libvirt"
    root_env = ENV_WIN_ROOT  # default tool-root env var (see _root_env)

    def __init__(
        self,
        runner: Runner | None = None,
        tool_root: str | os.PathLike[str] | None = None,
        *,
        check_platform: bool = True,
    ) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None
        self._check_platform = check_platform

    # -- config / roots
    def _root_env(self, cfg: Mapping[str, Any]) -> str:
        return self.root_env

    def _script(self, cfg: Mapping[str, Any], base: str) -> str:
        root = self._tool_root or os.environ.get(self._root_env(cfg), "")
        if not root:
            raise MissingToolError(
                f"missing_tool: {self.name}: devvm root not configured; set {self._root_env(cfg)} or pass tool_root")
        return f"{root.rstrip('/') or '/'}/{base}"

    def _validate(self, req: DeployRequest) -> dict[str, Any]:
        c = req.config
        check_config_keys(c, _ALLOWED_CONFIG, self.name)
        vm_name = c.get("vm_name")
        if not isinstance(vm_name, str) or not _VM_NAME_RE.match(vm_name):
            raise ConfigError(f"{self.name}: config.vm_name is required and must match {_VM_NAME_RE.pattern}")
        out: dict[str, Any] = {"vm_name": vm_name}
        for key, default in (("guest", self.default_guest), ("role", "dev")):
            v = c.get(key, default)
            if not isinstance(v, str) or not _TOKEN_RE.match(v):
                raise ConfigError(f"{self.name}: invalid {key} {v!r}")
            out[key] = v
        gd = c.get("guest_driver")
        if gd is not None and (not isinstance(gd, str) or not _TOKEN_RE.match(gd)):
            raise ConfigError(f"{self.name}: invalid guest_driver {gd!r}")
        if gd is not None:
            out["guest_driver"] = gd
        out["ram_mb"] = _pos_int(c, "ram_mb", 8192, self.name)
        out["vcpus"] = _pos_int(c, "vcpus", 4, self.name)
        out["disk_gb"] = _pos_int(c, "disk_gb", 40, self.name)
        force = c.get("force", False)
        if not isinstance(force, bool):
            raise ConfigError(f"{self.name}: force must be a boolean")
        out["force"] = force
        a = req.artifact
        if a.kind not in _KINDS:
            raise ConfigError(f"{self.name}: unsupported artifact kind {a.kind!r}; use {sorted(_KINDS)}")
        if not isinstance(a.digest, str) or not _DIGEST_RE.match(a.digest):
            raise ConfigError(f"{self.name}: artifact digest must be sha256:<64 hex>")
        return out

    def _root(self, workdir: Path, target_id: str) -> Path:
        if not isinstance(target_id, str) or not _TARGET_RE.match(target_id) or target_id.endswith("."):
            raise PathConfinementError(f"invalid target_id: {target_id!r}")
        return workdir.resolve() / self.name / target_id

    def _handle_root(self, handle: DeploymentHandle) -> Path | None:
        root = Path(handle.id)
        if not root.is_absolute() or ".." in root.parts:
            raise PathConfinementError(f"invalid handle id: {handle.id!r}")
        if root.name != handle.target_id or root.parent.name != self.name:
            raise PathConfinementError(f"handle id does not look like a {self.name} deployment: {handle.id!r}")
        if not os.path.lexists(root):
            return None
        if root.is_symlink() or not (root / _MARKER).is_file():
            raise PathConfinementError(f"refusing to touch unmarked path: {handle.id!r}")
        return root

    @staticmethod
    def _load(root: Path) -> dict:
        try:
            return json.loads((root / _MARKER).read_text())
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _log(root: Path, msg: str) -> None:
        with (root / "events.log").open("a") as f:
            f.write(f"{now_rfc3339()} {msg}\n")

    def _env(self, cfg: Mapping[str, Any], root: Path) -> dict[str, str]:
        env = dict(os.environ)
        env.update({
            "VM_NAME": cfg["vm_name"], "GUEST": cfg["guest"], "ROLE": cfg["role"],
            "HYPERVISOR": self.hypervisor, "VM_DIR": str(root / "vm"),
            "VM_RAM_MB": str(cfg["ram_mb"]), "VM_VCPUS": str(cfg["vcpus"]), "VM_DISK_GB": str(cfg["disk_gb"]),
        })
        return env

    def _state_cfg(self, st: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "vm_name": st.get("vm_name", ""), "guest": st.get("guest", self.default_guest),
            "role": st.get("role", "dev"), "guest_driver": st.get("guest_driver"),
            "ram_mb": st.get("ram_mb", 8192), "vcpus": st.get("vcpus", 4), "disk_gb": st.get("disk_gb", 40),
        }

    # -- API
    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if self._check_platform and host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else {
            t for t in self.required_tools if self._runner.which(t)}
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = self._validate(req)
        root = self._root(req.workdir, req.target_id)
        cdig = config_digest(req.artifact, {k: v for k, v in cfg.items()})
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created_at = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created_at)
        endpoints = {"vm_name": cfg["vm_name"], "state_dir": str(root)}
        up_to_date = prior.get("config_digest") == cdig and not cfg["force"]

        if req.dry_run:
            note = ("dry-run: already up to date" if up_to_date
                    else f"dry-run: would provision VM {cfg['vm_name']!r} ({cfg['guest']}) via {self.name}")
            return DeployResult(handle, endpoints, (note,))
        if up_to_date:
            return DeployResult(handle, endpoints, ())

        argv = [self._script(cfg, "provision.sh")]
        if cfg["force"]:
            argv.append("--force")
        root.mkdir(parents=True, exist_ok=True)
        r = self._runner.run(argv, timeout_s=_PROVISION_TIMEOUT_S, env=self._env(cfg, root))
        if r.exit_code != 0:
            self._log(root, f"provision failed exit={r.exit_code}")
            if not prior:
                # no marker was ever written: don't leave an unmarked directory behind
                shutil.rmtree(root, ignore_errors=True)
            raise OrchestratorError(
                f"{self.name}: provision failed (exit {r.exit_code}): {(r.stderr or r.stdout).strip()}")
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created_at, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            **{k: v for k, v in cfg.items() if k != "force"},
        }, sort_keys=True))
        self._log(root, f"provisioned vm {cfg['vm_name']} guest={cfg['guest']} artifact={req.artifact.digest}")
        return DeployResult(handle, endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        st = self._load(root)
        if not st.get("vm_name"):
            return DeploymentStatus("failed", False, "state marker unreadable", st)
        raw: dict[str, Any] = dict(st)
        try:
            cfg = self._state_cfg(st)
            r = self._runner.run([self._script(cfg, "vm.sh"), "status"], timeout_s=60, env=self._env(cfg, root))
        except Exception as e:  # noqa: BLE001
            raw["backend"] = {"error": str(e)}
            return DeploymentStatus("unknown", False, f"cannot check VM: {e}", raw)
        raw["backend"] = {"exit_code": r.exit_code, "stdout": r.stdout.strip()}
        # ``vm.sh status`` prints the hypervisor state on its first line
        state = next((ln.strip().lower() for ln in r.stdout.splitlines() if ln.strip()), "")
        if state.startswith(("guest:", "ssh")):
            state = ""
        if state in _VM_STATES:
            phase, healthy = _VM_STATES[state]
            return DeploymentStatus(phase, healthy, f"vm {state}", raw)
        if "failed to get domain" in (r.stderr + r.stdout).lower():
            return DeploymentStatus("failed", False, "VM not found", raw)
        return DeploymentStatus("unknown", False, "hypervisor did not report a VM state", raw)

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        root = self._handle_root(handle)
        if root is None or not (root / "events.log").exists():
            return ""
        lines = (root / "events.log").read_text().splitlines()
        if since:
            lines = [ln for ln in lines if ln.split(" ", 1)[0] >= since]
        picked = lines[-tail:] if tail > 0 else []
        return "\n".join(picked) + "\n" if picked else ""

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ConfigError("exec argv must be a non-empty list of strings")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        cfg = self._state_cfg(self._load(root))
        r = self._runner.run([self._script(cfg, "vm.sh"), "ssh", *argv], timeout_s=timeout_s,
                             env=self._env(cfg, root))
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        cfg = self._state_cfg(self._load(root))
        try:
            script = self._script(cfg, "vm.sh")
            r = self._runner.run(["bash", "-c", 'printf y | exec "$0" destroy', script],
                                 timeout_s=_CMD_TIMEOUT_S, env=self._env(cfg, root))
            if r.exit_code != 0 and not force:
                raise OrchestratorError(
                    f"{self.name}: destroy failed (exit {r.exit_code}): {(r.stderr or r.stdout).strip()}")
        except MissingToolError:
            if not force:
                raise
        shutil.rmtree(root, ignore_errors=force)


class LibvirtDriver(VmFacadeDriver):
    name = "libvirt"
    maturity = "beta"
    platforms = frozenset({"linux"})
    required_tools = frozenset({"virsh"})
    default_guest = "ubuntu"
    hypervisor = "libvirt"

    def _root_env(self, cfg: Mapping[str, Any]) -> str:
        sel = (cfg.get("guest_driver") or cfg.get("guest") or "").lower()
        return ENV_WIN_ROOT if sel.startswith("win") else ENV_LIN_ROOT


DRIVER = LibvirtDriver()


def fake_vm_sh(argv: list[str]) -> RunResult:
    return RunResult(0, "running\n" if argv[-1] == "status" else "ok", "")


def make_test_driver() -> LibvirtDriver:
    return LibvirtDriver(FakeRunner(fake_vm_sh, tools={"virsh", "bash"}), tool_root="/fake/devvm")


# ---------------------------------------------------------------- EXAMPLES
def _build_examples() -> list[DeployRequest]:
    base = Path(tempfile.mkdtemp(prefix="devenv-libvirt-ex-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    wd = base / "work"
    art = ArtifactRef("vm_image", "ubuntu-base", "1.0.0", "sha256:" + "0" * 64)
    return [
        DeployRequest("ex-lin-dev", "localhost", art, {"vm_name": "ex-lin-dev", "guest": "ubuntu", "role": "dev"}, wd),
        DeployRequest("ex-win", "localhost", art,
                      {"vm_name": "ex-win", "guest": "windows11", "ram_mb": 12288, "vcpus": 6, "disk_gb": 80}, wd),
        DeployRequest("ex-dry", "localhost", art, {"vm_name": "ex-dry", "guest": "fedora", "role": "ai"}, wd,
                      dry_run=True),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
