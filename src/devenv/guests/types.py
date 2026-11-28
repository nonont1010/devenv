"""GuestOS contract types (self-contained; see contracts/guest-os.md).

Note: the spec lists both a ``status: str`` attribute and a ``status()`` method
on ``GuestOSDriver``; they collide. The maturity attribute is therefore named
``maturity`` here (same deviation as the orchestrators).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable

from ..orchestrators.types import ExecResult

__all__ = [
    "ConfigError", "DependencyFault", "ExecResult", "GuestHandle", "GuestOSDriver", "GuestOSError",
    "GuestProvisionRequest", "GuestStatus", "GuestTimeout", "MissingToolError", "NAME_RE",
    "PHASES", "UnknownDriverError", "validate_name",
]

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
PHASES = frozenset({"pending", "provisioning", "ready", "degraded", "failed", "stopped", "unknown"})


# ---------------------------------------------------------------- errors
class GuestOSError(Exception):
    """Base class for guest driver failures. ``code`` aligns with core ERROR_CODES where possible."""

    code = "internal"


class UnknownDriverError(GuestOSError, KeyError):
    code = "invalid_input"

    def __str__(self) -> str:  # KeyError would repr() the message
        return str(self.args[0]) if self.args else ""


class ConfigError(GuestOSError, ValueError):
    code = "invalid_input"


class DependencyFault(GuestOSError):
    """The backing tool/hypervisor/guest failed."""

    code = "dependency_fault"


class GuestTimeout(DependencyFault):
    code = "timeout"


class MissingToolError(GuestOSError):
    code = "missing_tool"


# ---------------------------------------------------------------- data
@dataclass(frozen=True)
class GuestProvisionRequest:
    host_id: str
    name: str  # VM name; pattern ^[a-z][a-z0-9-]{0,62}$
    arch: str
    distro: str | None  # ubuntu|fedora|omarchy|... for linux
    role: str | None  # lin-devvm: dev|ai
    ram_mb: int
    vcpus: int
    disk_gb: int
    force: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GuestHandle:
    driver: str
    host_id: str
    name: str
    ssh_endpoint: str  # host:port
    state_dir: str  # e.g. ~/vms/win-devvm


@dataclass(frozen=True)
class GuestStatus:
    phase: str  # pending|provisioning|ready|degraded|failed|stopped|unknown
    healthy: bool
    message: str
    raw: Mapping[str, Any] = field(default_factory=dict)


@runtime_checkable
class GuestOSDriver(Protocol):
    name: str
    os: str  # linux|windows|freebsd|openbsd|macos
    arches: frozenset[str]  # amd64|arm64
    host_backends: frozenset[str]  # libvirt|parallels|qemu|tart|proxmox
    maturity: str  # "stable" | "beta" | "scaffold"

    def provision(self, req: GuestProvisionRequest) -> GuestHandle: ...
    def wait_ready(self, handle: GuestHandle, *, timeout_s: int) -> None: ...
    def status(self, handle: GuestHandle) -> GuestStatus: ...
    def ssh(self, handle: GuestHandle, argv: list[str] | None = None) -> ExecResult: ...
    def push(self, handle: GuestHandle, local: str, remote: str) -> None: ...
    def pull(self, handle: GuestHandle, remote: str, local: str) -> None: ...
    def checkpoint(self, handle: GuestHandle, name: str) -> None: ...
    def rollback(self, handle: GuestHandle, name: str) -> None: ...
    def destroy(self, handle: GuestHandle, *, force: bool = False) -> None: ...


def validate_name(name: str) -> str:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ConfigError(f"invalid guest name {name!r}; must match {NAME_RE.pattern}")
    return name
