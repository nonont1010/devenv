"""linux_libvirt driver: delegates to the ``lin-devvm`` CLIs (``provision.sh`` / ``vm.sh``).

Tool root resolution (first match wins):

1. ``tool_root`` constructor argument
2. ``DEVENV_LIN_DEVVM_ROOT`` environment variable
3. none -> :class:`MissingToolError` at first use (no hard-coded personal path).

Scripts are invoked as absolute paths (argv list, never via a shell), with the
VM selected through ``VM_NAME`` / ``VM_DIR`` (+ ``GUEST`` / ``ROLE`` at provision time).

Caveats of the underlying CLI: ``vm.sh destroy`` asks for an interactive
confirmation, so destroy runs it via a fixed ``bash -c 'printf y | exec "$0" destroy'``
wrapper (the script path is passed as ``$0``, never interpolated). ``vm.sh checkpoint``
is an offline snapshot; the VM is left stopped.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from ..orchestrators.runner import FakeRunner, RunResult, Runner, SubprocessRunner
from .types import (
    ConfigError, DependencyFault, ExecResult, GuestHandle, GuestProvisionRequest, GuestStatus,
    GuestTimeout, MissingToolError, validate_name,
)

ENV_ROOT = "DEVENV_LIN_DEVVM_ROOT"
_DEFAULT_PROVISION_TIMEOUT_S = 3600
_CMD_TIMEOUT_S = 300
_ROLES = frozenset({"dev", "ai"})


def _cksum(data: bytes) -> int:
    """POSIX ``cksum`` CRC (lin-devvm derives the SSH port from it)."""
    crc = 0
    n, tail = len(data), bytearray()
    while n:
        tail.append(n & 0xFF)
        n >>= 8
    for b in data + bytes(tail):
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
            crc &= 0xFFFFFFFF
    return (~crc) & 0xFFFFFFFF


def _ssh_port(name: str) -> int:
    return 2300 + _cksum(name.encode()) % 899


class LinuxLibvirtDriver:
    name = "linux_libvirt"
    os = "linux"
    arches = frozenset({"amd64", "arm64"})
    host_backends = frozenset({"libvirt"})
    maturity = "stable"

    def __init__(self, runner: Runner | None = None, tool_root: str | os.PathLike[str] | None = None) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None

    # ------------------------------------------------------------ helpers
    def _root(self) -> str:
        root = self._tool_root or os.environ.get(ENV_ROOT, "")
        if not root:
            raise MissingToolError(f"lin-devvm root not configured: set {ENV_ROOT} or pass tool_root")
        return root.rstrip("/") or "/"

    def _script(self, base: str) -> str:
        return f"{self._root()}/{base}"

    def _env(self, extra: Mapping[str, str]) -> dict[str, str]:
        merged = dict(os.environ)
        merged.update(extra)
        return merged

    def _handle_env(self, handle: GuestHandle) -> dict[str, str]:
        validate_name(handle.name)
        env = {"VM_NAME": handle.name}
        if handle.state_dir:
            env["VM_DIR"] = handle.state_dir
        return self._env(env)

    def _run(self, argv: list[str], env: Mapping[str, str], timeout_s: int, what: str) -> RunResult:
        res = self._runner.run(argv, timeout_s=timeout_s, env=env)
        if res.exit_code == 124:
            raise GuestTimeout(f"{what}: timed out after {timeout_s}s")
        return res

    def _vm(self, handle: GuestHandle, args: list[str], what: str, timeout_s: int = _CMD_TIMEOUT_S) -> RunResult:
        res = self._run([self._script("vm.sh"), *args], self._handle_env(handle), timeout_s, what)
        if res.exit_code != 0:
            raise DependencyFault(f"{what} failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")
        return res

    # ------------------------------------------------------------ contract
    def provision(self, req: GuestProvisionRequest) -> GuestHandle:
        validate_name(req.name)
        role = req.role or "dev"
        if role not in _ROLES:
            raise ConfigError(f"linux_libvirt: role {role!r} not in {sorted(_ROLES)}")
        if req.arch not in self.arches:
            raise ConfigError(f"linux_libvirt: unsupported arch {req.arch!r}")
        for field_name in ("ram_mb", "vcpus", "disk_gb"):
            v = getattr(req, field_name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ConfigError(f"linux_libvirt: {field_name} must be a positive integer")
        home = os.environ.get("HOME", "")
        state_dir = str(req.extra.get("state_dir") or f"{home}/vms/{req.name}")
        env = {
            "GUEST": req.distro or "ubuntu",
            "ROLE": role,
            "VM_NAME": req.name,
            "VM_DIR": state_dir,
            "VM_RAM_MB": str(req.ram_mb),
            "VM_VCPUS": str(req.vcpus),
            "VM_DISK_GB": str(req.disk_gb),
        }
        port = req.extra.get("ssh_port") or _ssh_port(req.name)
        env["SSH_PORT"] = str(port)
        argv = [self._script("provision.sh")]
        if req.force:
            argv.append("--force")
        timeout_s = int(req.extra.get("timeout_s", _DEFAULT_PROVISION_TIMEOUT_S))
        res = self._run(argv, self._env(env), timeout_s, "provision")
        if res.exit_code != 0:
            raise DependencyFault(f"provision failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")
        return GuestHandle(self.name, req.host_id, req.name, f"127.0.0.1:{port}", state_dir)

    def wait_ready(self, handle: GuestHandle, *, timeout_s: int) -> None:
        env = self._handle_env(handle)
        env["WAIT_TIMEOUT"] = str(int(timeout_s))
        res = self._run([self._script("vm.sh"), "wait"], env, int(timeout_s) + 30, "wait_ready")
        if res.exit_code != 0:
            raise DependencyFault(f"wait_ready failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")

    def status(self, handle: GuestHandle) -> GuestStatus:
        res = self._run([self._script("vm.sh"), "status"], self._handle_env(handle), 60, "status")
        out = res.stdout.strip()
        raw = {"exit_code": res.exit_code, "stdout": res.stdout, "stderr": res.stderr}
        if res.exit_code != 0:
            return GuestStatus("unknown", False, (res.stderr or out or "status failed").strip(), raw)
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        dom = lines[0].lower() if lines else ""
        guest = next((ln[len("guest:"):].strip() for ln in lines if ln.lower().startswith("guest:")), "")
        g = guest.upper()
        raw = {**raw, "domain": dom, "guest": guest}
        if "shut off" in dom:
            return GuestStatus("stopped", False, f"domain {dom}", raw)
        if g.startswith("DONE") and dom == "running":
            return GuestStatus("ready", True, guest, raw)
        if g.startswith("DONE"):
            return GuestStatus("degraded", False, f"guest {guest}; domain {dom}", raw)
        if g.startswith("FAILED"):
            return GuestStatus("failed", False, guest, raw)
        if dom == "running":
            return GuestStatus("provisioning", False, guest or "running", raw)
        if dom:
            return GuestStatus("degraded", False, f"domain {dom}", raw)
        return GuestStatus("unknown", False, out or "no status output", raw)

    def ssh(self, handle: GuestHandle, argv: list[str] | None = None, *, timeout_s: int = 120) -> ExecResult:
        args = ["ssh"]
        if argv:
            args += list(argv)
        res = self._run([self._script("vm.sh"), *args], self._handle_env(handle), timeout_s, "ssh")
        return ExecResult(res.exit_code, res.stdout, res.stderr)

    def push(self, handle: GuestHandle, local: str, remote: str) -> None:
        self._vm(handle, ["push", local, remote], "push")

    def pull(self, handle: GuestHandle, remote: str, local: str) -> None:
        self._vm(handle, ["pull", remote, local], "pull")

    def checkpoint(self, handle: GuestHandle, name: str) -> None:
        self._vm(handle, ["checkpoint", validate_name(name)], "checkpoint")

    def rollback(self, handle: GuestHandle, name: str) -> None:
        self._vm(handle, ["rollback", validate_name(name)], "rollback")

    def destroy(self, handle: GuestHandle, *, force: bool = False) -> None:
        """Idempotent: a VM that is already gone is not an error."""
        vm = self._script("vm.sh")
        env = self._handle_env(handle)
        res = self._run(["bash", "-c", 'printf y | exec "$0" destroy', vm], env, _CMD_TIMEOUT_S, "destroy")
        if res.exit_code == 0:
            return
        gone = self.status(handle)
        if gone.phase in {"unknown", "stopped"} and not Path(handle.state_dir or "/nonexistent").exists():
            return
        if force:
            return
        raise DependencyFault(f"destroy failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")


DRIVER = LinuxLibvirtDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="local", name="lin-example-dev", arch="amd64", distro="ubuntu", role="dev",
        ram_mb=8192, vcpus=4, disk_gb=40,
    ),
    GuestProvisionRequest(
        host_id="local", name="lin-example-ai", arch="amd64", distro="fedora", role="ai",
        ram_mb=12288, vcpus=6, disk_gb=40, force=True,
    ),
]


def make_test_driver(runner: Runner | None = None) -> LinuxLibvirtDriver:
    """Driver wired to a FakeRunner (or the given runner) with tool_root ``/fake/lin-devvm``."""
    return LinuxLibvirtDriver(runner or FakeRunner(tools={"bash"}), tool_root="/fake/lin-devvm")
