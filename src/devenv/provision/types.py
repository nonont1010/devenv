"""Provisioner data types and the remote-runner seam."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from devenv.orchestrators.runner import RunResult


class RemoteRunner(Protocol):
    """Runs argv on the target host (SSH, or local subprocess for ``reach.ssh == 'local'``)."""

    def run(self, argv: list[str], *, timeout_s: int = 600) -> RunResult: ...

    def which_remote(self, tool: str) -> str | None: ...


@dataclass
class ComponentResult:
    id: str
    status: str  # ok | planned | skipped | failed
    detail: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "status": self.status, "detail": self.detail}


@dataclass
class ProvisionReport:
    host_id: str
    os_family: str
    distro: str
    stack: list[str]
    dry_run: bool
    components: list[ComponentResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "os_family": self.os_family,
            "distro": self.distro,
            "stack": list(self.stack),
            "dry_run": self.dry_run,
            "components": [c.to_dict() for c in self.components],
        }
