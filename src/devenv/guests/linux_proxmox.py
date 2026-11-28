"""linux_proxmox driver: scaffold for Proxmox cloud-init / prox-k8s integration."""

from __future__ import annotations

import os

from ..orchestrators.runner import FakeRunner, Runner, SubprocessRunner
from .types import (
    ConfigError, DependencyFault, ExecResult, GuestHandle, GuestProvisionRequest, GuestStatus,
    validate_name,
)

_SCAFFOLD_MSG = "linux_proxmox scaffold; wire to prox-k8s/cloud-init later"


class LinuxProxmoxDriver:
    name = "linux_proxmox"
    os = "linux"
    arches = frozenset({"amd64"})
    host_backends = frozenset({"proxmox"})
    maturity = "scaffold"

    def __init__(self, runner: Runner | None = None, tool_root: str | os.PathLike[str] | None = None) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None

    def _fault(self, what: str) -> DependencyFault:
        return DependencyFault(f"{what}: {_SCAFFOLD_MSG}")

    def provision(self, req: GuestProvisionRequest) -> GuestHandle:
        validate_name(req.name)
        if req.arch not in self.arches:
            raise ConfigError(f"linux_proxmox: unsupported arch {req.arch!r}")
        raise self._fault("provision")

    def wait_ready(self, handle: GuestHandle, *, timeout_s: int) -> None:
        validate_name(handle.name)
        raise self._fault("wait_ready")

    def status(self, handle: GuestHandle) -> GuestStatus:
        if handle.driver != self.name:
            return GuestStatus("unknown", False, f"unknown handle driver {handle.driver!r}", {"handle": handle.name})
        return GuestStatus("unknown", False, _SCAFFOLD_MSG, {"handle": handle.name})

    def ssh(self, handle: GuestHandle, argv: list[str] | None = None, *, timeout_s: int = 120) -> ExecResult:
        validate_name(handle.name)
        raise self._fault("ssh")

    def push(self, handle: GuestHandle, local: str, remote: str) -> None:
        validate_name(handle.name)
        raise self._fault("push")

    def pull(self, handle: GuestHandle, remote: str, local: str) -> None:
        validate_name(handle.name)
        raise self._fault("pull")

    def checkpoint(self, handle: GuestHandle, name: str) -> None:
        validate_name(handle.name)
        validate_name(name)
        raise self._fault("checkpoint")

    def rollback(self, handle: GuestHandle, name: str) -> None:
        validate_name(handle.name)
        validate_name(name)
        raise self._fault("rollback")

    def destroy(self, handle: GuestHandle, *, force: bool = False) -> None:
        validate_name(handle.name)


DRIVER = LinuxProxmoxDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="proxmox-control", name="lin-px-example", arch="amd64", distro="ubuntu",
        role="dev", ram_mb=4096, vcpus=2, disk_gb=32,
    ),
]


def make_test_driver(runner: Runner | None = None) -> LinuxProxmoxDriver:
    return LinuxProxmoxDriver(runner or FakeRunner())