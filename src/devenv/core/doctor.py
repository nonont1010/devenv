"""Host doctor: which expected tools are missing (PATH lookup, injectable)."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .errors import DevenvError
from .hosts import Host

# capability -> executables expected on PATH. Proxmox tooling lives on the Proxmox node itself.
TOOLS_BY_CAPABILITY = {
    "docker": ["docker"],
    "podman": ["podman"],
    "apple_container": ["container"],
    "kubernetes": ["kubectl"],
    "libvirt": ["virsh"],
    "parallels": ["prlctl"],
    "tart": ["tart"],
    "qemu": ["qemu-img"],
    "qemu_bsd": ["qemu-img"],
    "virtualbox": ["VBoxManage"],
    "multipass": ["multipass"],
    "cvm": ["cvm"],
    "iacforge": ["iacforge"],
    "local_fs": [],
    "proxmox": [],
}


@dataclass
class DoctorReport:
    host: str
    checked_tools: list[str]
    missing_tools: list[str]
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing_tools

    def to_dict(self) -> dict:
        return {
            "host": self.host,
            "ok": self.ok,
            "checked_tools": self.checked_tools,
            "missing_tools": self.missing_tools,
            "warnings": self.warnings,
        }


def expected_tools(host: Host) -> list[str]:
    caps = host.capabilities
    names = [*caps.get("hypervisors", []), *caps.get("container_engines", []), *caps.get("orchestrators", [])]
    tools: set[str] = set()
    for n in names:
        tools.update(TOOLS_BY_CAPABILITY.get(n, []))
    return sorted(tools)


def doctor(
    host: Host,
    which: Callable[[str], str | None] = shutil.which,
    extra_tools: Iterable[str] = (),
) -> DoctorReport:
    tools = sorted(set(expected_tools(host)) | set(extra_tools))
    missing = [t for t in tools if not which(t)]
    warnings: list[str] = []
    if host.reach.get("ssh") != "local":
        warnings.append("PATH checked on the invoking machine; remote probing is not performed")
    return DoctorReport(host=host.id, checked_tools=tools, missing_tools=missing, warnings=warnings)


def require_orchestrator(host: Host, orchestrator: str) -> None:
    """Raise unsupported_platform if the host_type cannot run *orchestrator* (TC-11)."""
    if orchestrator not in host.capabilities.get("orchestrators", []):
        raise DevenvError(
            "unsupported_platform",
            f"host {host.id} ({host.host_type}) does not support orchestrator {orchestrator!r}",
        )
