"""macos_tart driver: macOS guests via the ``tart`` CLI on Apple Silicon."""

from __future__ import annotations

import os
import re
import time
from typing import Mapping

from ..orchestrators.runner import FakeRunner, RunResult, Runner, SubprocessRunner
from .types import (
    ConfigError, DependencyFault, ExecResult, GuestHandle, GuestProvisionRequest, GuestStatus,
    GuestTimeout, MissingToolError, validate_name,
)

_DEFAULT_IMAGE = "ghcr.io/cirruslabs/macos-sequoia-base:latest"
_DEFAULT_SSH_USER = "admin"
_CMD_TIMEOUT_S = 120
_POLL_INTERVAL_S = 2
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class MacosTartDriver:
    name = "macos_tart"
    os = "macos"
    arches = frozenset({"arm64"})
    host_backends = frozenset({"tart"})
    maturity = "beta"

    def __init__(self, runner: Runner | None = None, tool_root: str | os.PathLike[str] | None = None) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None

    def _tart(self) -> str:
        path = self._runner.which("tart")
        if not path:
            raise MissingToolError("tart CLI not found on PATH")
        return path

    def _run(self, argv: list[str], timeout_s: int, what: str, env: Mapping[str, str] | None = None) -> RunResult:
        res = self._runner.run(argv, timeout_s=timeout_s, env=env)
        if res.exit_code == 124:
            raise GuestTimeout(f"{what}: timed out after {timeout_s}s")
        return res

    def _tart_run(self, args: list[str], timeout_s: int, what: str) -> RunResult:
        return self._run([self._tart(), *args], timeout_s, what)

    def _guest_ip(self, name: str, timeout_s: int = 30) -> str:
        res = self._tart_run(["ip", name], timeout_s, "tart ip")
        text = (res.stdout or res.stderr or "").strip()
        if res.exit_code != 0:
            return ""
        m = _IP_RE.search(text)
        return m.group(0) if m else text if _IP_RE.fullmatch(text) else ""

    def _endpoint_host(self, handle: GuestHandle) -> str:
        ep = handle.ssh_endpoint
        if ep and not ep.startswith("0.0.0.0"):
            return ep.split(":", 1)[0]
        ip = self._guest_ip(handle.name)
        if not ip:
            raise DependencyFault(f"no IP for VM {handle.name!r}; call wait_ready first")
        return ip

    def provision(self, req: GuestProvisionRequest) -> GuestHandle:
        validate_name(req.name)
        if req.arch not in self.arches:
            raise ConfigError(f"macos_tart: unsupported arch {req.arch!r}")
        for field_name in ("ram_mb", "vcpus"):
            v = getattr(req, field_name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ConfigError(f"macos_tart: {field_name} must be a positive integer")
        image = str(req.distro or req.extra.get("image") or _DEFAULT_IMAGE)
        home = os.environ.get("HOME", "")
        ssh_user = str(req.extra.get("ssh_user") or _DEFAULT_SSH_USER)
        state_dir = str(req.extra.get("state_dir") or f"{home}/vms/tart/{req.name}")
        meta = f"{ssh_user}:{state_dir}"

        res = self._tart_run(["clone", image, req.name], _CMD_TIMEOUT_S, "tart clone")
        if res.exit_code != 0 and not (req.force and "already" in (res.stderr + res.stdout).lower()):
            raise DependencyFault(f"tart clone failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")

        if req.ram_mb:
            self._tart_run(["set", req.name, "--memory", str(req.ram_mb // 1024)], _CMD_TIMEOUT_S, "tart set memory")
        if req.vcpus:
            self._tart_run(["set", req.name, "--cpu", str(req.vcpus)], _CMD_TIMEOUT_S, "tart set cpu")

        return GuestHandle(self.name, req.host_id, req.name, "0.0.0.0:22", meta)

    def wait_ready(self, handle: GuestHandle, *, timeout_s: int) -> None:
        validate_name(handle.name)
        st = self.status(handle)
        if st.phase not in {"ready", "provisioning"} or not st.healthy:
            boot_timeout = min(60, max(10, timeout_s // 4))
            res = self._tart_run(["run", "--no-graphics", handle.name], boot_timeout, "tart run")
            if res.exit_code not in {0, 124}:
                msg = (res.stderr or res.stdout).strip()
                if "already" not in msg.lower() and "running" not in msg.lower():
                    raise DependencyFault(f"tart run failed (exit {res.exit_code}): {msg}")

        deadline = time.monotonic() + timeout_s
        last_err = ""
        while time.monotonic() < deadline:
            ip = self._guest_ip(handle.name, timeout_s=30)
            if ip:
                return
            last_err = "no IP yet"
            time.sleep(_POLL_INTERVAL_S)
        raise GuestTimeout(f"wait_ready: no IP for {handle.name!r} after {timeout_s}s ({last_err})")

    def status(self, handle: GuestHandle) -> GuestStatus:
        validate_name(handle.name)
        list_res = self._tart_run(["list"], 60, "tart list")
        raw: dict[str, object] = {
            "list_exit": list_res.exit_code,
            "list_stdout": list_res.stdout,
            "list_stderr": list_res.stderr,
        }
        if list_res.exit_code != 0:
            return GuestStatus("unknown", False, (list_res.stderr or list_res.stdout).strip() or "tart list failed", raw)

        names = {ln.split()[0] for ln in list_res.stdout.splitlines() if ln.strip()}
        if handle.name not in names:
            return GuestStatus("unknown", False, f"VM {handle.name!r} not in tart list", raw)

        get_res = self._tart_run(["get", handle.name], 60, "tart get")
        raw["get_stdout"] = get_res.stdout
        raw["get_stderr"] = get_res.stderr
        detail = (get_res.stdout or "").lower()
        ip = self._guest_ip(handle.name, timeout_s=15)

        if "running" in detail or ip:
            phase = "ready" if ip else "provisioning"
            healthy = bool(ip)
            msg = f"running; ip={ip or 'pending'}"
            return GuestStatus(phase, healthy, msg, raw)
        if "stopped" in detail or "stop" in detail:
            return GuestStatus("stopped", False, "stopped", raw)
        if get_res.exit_code != 0:
            return GuestStatus("unknown", False, (get_res.stderr or get_res.stdout).strip(), raw)
        return GuestStatus("provisioning", False, detail or handle.name, raw)

    def ssh(self, handle: GuestHandle, argv: list[str] | None = None, *, timeout_s: int = 120) -> ExecResult:
        validate_name(handle.name)
        user = _DEFAULT_SSH_USER
        if handle.state_dir and ":" in handle.state_dir:
            user = handle.state_dir.split(":", 1)[0]
        host = self._endpoint_host(handle)
        ssh_argv = [
            "ssh",
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            f"{user}@{host}",
        ]
        if argv:
            ssh_argv += ["--", *argv]
        res = self._run(ssh_argv, timeout_s, "ssh")
        return ExecResult(res.exit_code, res.stdout, res.stderr)

    def push(self, handle: GuestHandle, local: str, remote: str) -> None:
        validate_name(handle.name)
        user = handle.state_dir.split(":", 1)[0] if handle.state_dir and ":" in handle.state_dir else _DEFAULT_SSH_USER
        host = self._endpoint_host(handle)
        res = self._run(["scp", local, f"{user}@{host}:{remote}"], _CMD_TIMEOUT_S, "scp push")
        if res.exit_code != 0:
            raise DependencyFault(f"push failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")

    def pull(self, handle: GuestHandle, remote: str, local: str) -> None:
        validate_name(handle.name)
        user = handle.state_dir.split(":", 1)[0] if handle.state_dir and ":" in handle.state_dir else _DEFAULT_SSH_USER
        host = self._endpoint_host(handle)
        res = self._run(["scp", f"{user}@{host}:{remote}", local], _CMD_TIMEOUT_S, "scp pull")
        if res.exit_code != 0:
            raise DependencyFault(f"pull failed (exit {res.exit_code}): {(res.stderr or res.stdout).strip()}")

    def checkpoint(self, handle: GuestHandle, name: str) -> None:
        validate_name(handle.name)
        validate_name(name)
        raise ConfigError("macos_tart: checkpoint not supported by tart facade")

    def rollback(self, handle: GuestHandle, name: str) -> None:
        validate_name(handle.name)
        validate_name(name)
        raise ConfigError("macos_tart: rollback not supported by tart facade")

    def destroy(self, handle: GuestHandle, *, force: bool = False) -> None:
        validate_name(handle.name)
        stop = self._tart_run(["stop", handle.name], _CMD_TIMEOUT_S, "tart stop")
        if stop.exit_code not in {0, 1} and not force:
            msg = (stop.stderr or stop.stdout).strip()
            if "not found" not in msg.lower() and "no vm" not in msg.lower():
                raise DependencyFault(f"tart stop failed (exit {stop.exit_code}): {msg}")
        delete = self._tart_run(["delete", handle.name], _CMD_TIMEOUT_S, "tart delete")
        if delete.exit_code == 0:
            return
        msg = (delete.stderr or delete.stdout).strip()
        if "not found" in msg.lower() or "no vm" in msg.lower():
            return
        if force:
            return
        raise DependencyFault(f"tart delete failed (exit {delete.exit_code}): {msg}")


DRIVER = MacosTartDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="local", name="macos-tart-example", arch="arm64",
        distro="ghcr.io/cirruslabs/macos-sequoia-base:latest",
        role=None, ram_mb=8192, vcpus=4, disk_gb=80,
    ),
]


def _fake_tart_handler(argv: list[str]) -> RunResult:
    """Minimal tart/ssh/scp simulator so contract tests stay offline and fast."""
    if not argv:
        return RunResult(1, "", "empty argv")
    tool = argv[0].rsplit("/", 1)[-1]
    if tool == "tart":
        cmd = argv[1] if len(argv) > 1 else ""
        name = argv[2] if len(argv) > 2 else "vm"
        if cmd == "clone":
            return RunResult(0, f"cloned {name}\n", "")
        if cmd == "set":
            return RunResult(0, "", "")
        if cmd == "run":
            return RunResult(0, "", "")
        if cmd == "ip":
            return RunResult(0, "192.0.2.10\n", "")
        if cmd == "list":
            # Include example name so status sees the VM.
            return RunResult(0, "macos-tart-example\nother\n", "")
        if cmd == "get":
            return RunResult(0, "State: running\n", "")
        if cmd in {"stop", "delete"}:
            return RunResult(0, "", "")
        return RunResult(1, "", f"unsupported tart command {cmd}")
    if tool in {"ssh", "scp"}:
        return RunResult(0, "ok\n", "")
    return RunResult(127, "", f"not found: {tool}")


def make_test_driver(runner: Runner | None = None) -> MacosTartDriver:
    return MacosTartDriver(
        runner or FakeRunner(handler=_fake_tart_handler, tools={"tart", "ssh", "scp"}),
    )