"""openbsd_qemu driver: scaffold until OpenBSD cloud images land in win-devvm."""

from __future__ import annotations

import os

from ..orchestrators.runner import FakeRunner, Runner, SubprocessRunner
from .types import (
    ConfigError, DependencyFault, ExecResult, GuestHandle, GuestProvisionRequest, GuestStatus,
    validate_name,
)

_SCAFFOLD_MSG = "openbsd guest not implemented upstream; scaffold only"


class OpenbsdQemuDriver:
    name = "openbsd_qemu"
    os = "openbsd"
    arches = frozenset({"amd64", "arm64"})
    host_backends = frozenset({"qemu"})
    maturity = "scaffold"

    def __init__(self, runner: Runner | None = None, tool_root: str | os.PathLike[str] | None = None) -> None:
        self._runner: Runner = runner or SubprocessRunner()
        self._tool_root = str(tool_root) if tool_root else None

    def _fault(self, what: str) -> DependencyFault:
        return DependencyFault(f"{what}: {_SCAFFOLD_MSG}")

    def provision(self, req: GuestProvisionRequest) -> GuestHandle:
        validate_name(req.name)
        if req.arch not in self.arches:
            raise ConfigError(f"openbsd_qemu: unsupported arch {req.arch!r}")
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


DRIVER = OpenbsdQemuDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="local", name="openbsd-example", arch="amd64", distro="openbsd",
        role=None, ram_mb=4096, vcpus=2, disk_gb=24,
    ),
]


def make_test_driver(runner: Runner | None = None) -> OpenbsdQemuDriver:
    return OpenbsdQemuDriver(runner or FakeRunner())