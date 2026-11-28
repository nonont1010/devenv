"""windows_libvirt driver: delegates to the ``win-devvm`` CLIs (``provision.sh`` / ``vm.sh``).

Tool root resolution (first match wins):

1. ``tool_root`` constructor argument
2. ``DEVENV_WIN_DEVVM_ROOT`` environment variable
3. none -> :class:`MissingToolError` at first use (no hard-coded personal path).

Scripts are invoked as absolute paths (argv list, never via a shell), with the
VM selected through ``VM_NAME`` / ``VM_DIR`` and the hypervisor through ``HYPERVISOR``
(always ``libvirt`` here; see :mod:`devenv.guests.windows_parallels` for the sibling).

Caveats of the underlying CLI:

* ``vm.sh destroy`` asks for an interactive confirmation, so destroy runs it via a fixed
  ``bash -c 'printf y | exec "$0" destroy'`` wrapper (script path passed as ``$0``).
* ``vm.sh`` has **no** checkpoint/rollback subcommands; :meth:`checkpoint` and
  :meth:`rollback` raise :class:`ConfigError` with a clear message.
* The SSH port is derived by ``config.env`` from ``VM_NAME`` unless ``SSH_PORT`` is set.
  The handle's ``ssh_endpoint`` uses ``req.extra['ssh_port']`` / ``$SSH_PORT`` / ``2222``;
  it is informational (``vm.sh ssh|push|pull`` resolve the real destination themselves).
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

ENV_ROOT = "DEVENV_WIN_DEVVM_ROOT"
_DEFAULT_PROVISION_TIMEOUT_S = 7200
_CMD_TIMEOUT_S = 300
_DEFAULT_GUEST = "windows11"
_DEFAULT_SSH_PORT = "2222"


class WindowsDevvmDriver:
    """Shared implementation; subclasses pin ``name`` / ``arches`` / ``host_backends`` / ``hypervisor``."""

    name = "windows_devvm"
    os = "windows"
    arches: frozenset[str] = frozenset({"amd64"})
    host_backends: frozenset[str] = frozenset()
    maturity = "stable"
    hypervisor = ""
    # states of the first ``vm.sh status`` line (libvirt domstate / prlctl State)
    _STOPPED = frozenset({"shut off", "shut", "stopped", "off"})
    _RUNNING = frozenset({"running"})

    def __init__(self, runner: Runner | None = None, tool_root: str | os.PathLike[str] | None = None) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None

    # ------------------------------------------------------------ helpers
    def _root(self) -> str:
        root = self._tool_root or os.environ.get(ENV_ROOT, "")
        if not root:
            raise MissingToolError(f"win-devvm root not configured: set {ENV_ROOT} or pass tool_root")
        return root.rstrip("/") or "/"

    def _script(self, base: str) -> str:
        return f"{self._root()}/{base}"

    def _env(self, extra: Mapping[str, str]) -> dict[str, str]:
        merged = dict(os.environ)
        merged.update(extra)
        merged["HYPERVISOR"] = self.hypervisor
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
        if req.arch not in self.arches:
            raise ConfigError(f"{self.name}: unsupported arch {req.arch!r}")
        for field_name in ("ram_mb", "vcpus"):
            v = getattr(req, field_name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ConfigError(f"{self.name}: {field_name} must be a positive integer")
        home = str(Path.home())
        state_dir = str(req.extra.get("state_dir") or f"{home}/vms/{req.name}")
        env = {
            "GUEST": req.distro or _DEFAULT_GUEST,
            "VM_NAME": req.name,
            "VM_DIR": state_dir,
            "VM_RAM_MB": str(req.ram_mb),
            "VM_CPUS": str(req.vcpus),
            "VM_VCPUS": str(req.vcpus),
        }
        if isinstance(req.disk_gb, int) and not isinstance(req.disk_gb, bool) and req.disk_gb > 0:
            env["VM_DISK_GB"] = str(req.disk_gb)
        explicit_port = req.extra.get("ssh_port")
        if explicit_port:
            env["SSH_PORT"] = str(explicit_port)
        port = explicit_port or os.environ.get("SSH_PORT") or _DEFAULT_SSH_PORT
        endpoint = str(req.extra.get("ssh_endpoint") or f"127.0.0.1:{port}")
        argv = [self._script("provision.sh")]
        if req.force:
            argv.append("--force")
        timeout_s = int(req.extra.get("timeout_s", _DEFAULT_PROVISION_TIMEOUT_S))
        res = self._run(argv, self._env(env), timeout_s, "provision")
        if res.exit_code != 0:
            raise DependencyFault(f"provision failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")
        return GuestHandle(self.name, req.host_id, req.name, endpoint, state_dir)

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
        guest = next((ln[len("tools:"):].strip() for ln in lines if ln.lower().startswith("tools:")), "")
        g = guest.upper()
        raw = {**raw, "domain": dom, "guest": guest}
        if dom in self._STOPPED:
            return GuestStatus("stopped", False, f"domain {dom}", raw)
        running = dom in self._RUNNING
        if g.startswith("DONE") and running:
            return GuestStatus("ready", True, guest, raw)
        if g.startswith("DONE"):
            return GuestStatus("degraded", False, f"guest {guest}; domain {dom}", raw)
        if g.startswith("FAILED"):
            return GuestStatus("failed", False, guest, raw)
        if running:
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
        validate_name(name)
        raise ConfigError(f"{self.name}: checkpoint is not supported by win-devvm (vm.sh has no snapshot command)")

    def rollback(self, handle: GuestHandle, name: str) -> None:
        validate_name(name)
        raise ConfigError(f"{self.name}: rollback is not supported by win-devvm (vm.sh has no snapshot command)")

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


class WindowsLibvirtDriver(WindowsDevvmDriver):
    name = "windows_libvirt"
    os = "windows"
    arches = frozenset({"amd64"})
    host_backends = frozenset({"libvirt"})
    maturity = "stable"
    hypervisor = "libvirt"


DRIVER = WindowsLibvirtDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="local", name="win-example-dev", arch="amd64", distro="windows11", role=None,
        ram_mb=16384, vcpus=8, disk_gb=120,
    ),
]


def make_test_driver(runner: Runner | None = None) -> WindowsLibvirtDriver:
    """Driver wired to a FakeRunner (or the given runner) with tool_root ``/fake/win-devvm``."""
    return WindowsLibvirtDriver(runner or FakeRunner(tools={"bash"}), tool_root="/fake/win-devvm")
