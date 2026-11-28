# Contract: GuestOSDriver

A **guest OS driver** knows how to provision and day-2-control a VM guest of one OS family. Used when `BuildTarget.kind == "vm"`. Adding NetBSD, Haiku, or a new Linux distro = new driver (or new `distro` profile inside `linux_libvirt`), not a core change.

## Interface (normative)

```python
from typing import Protocol

class GuestOSDriver(Protocol):
    name: str                       # e.g. "linux_libvirt", "windows_libvirt", "windows_parallels", "freebsd_qemu", "openbsd_qemu", "macos_tart"
    os: str                         # linux|windows|freebsd|openbsd|macos
    arches: frozenset[str]          # amd64|arm64
    host_backends: frozenset[str]   # libvirt|parallels|qemu|tart|proxmox
    status: str                     # stable|beta|scaffold

    def provision(self, req: "GuestProvisionRequest") -> "GuestHandle":
        """Unattended create; --force semantics belong on the request."""

    def wait_ready(self, handle: "GuestHandle", *, timeout_s: int) -> None:
        """Block until SSH/tooling DONE or raise DependencyFault."""

    def status(self, handle: "GuestHandle") -> "GuestStatus":
        ...

    def ssh(self, handle: "GuestHandle", argv: list[str] | None = None) -> "ExecResult":
        ...

    def push(self, handle: "GuestHandle", local: str, remote: str) -> None: ...
    def pull(self, handle: "GuestHandle", remote: str, local: str) -> None: ...

    def checkpoint(self, handle: "GuestHandle", name: str) -> None: ...
    def rollback(self, handle: "GuestHandle", name: str) -> None: ...

    def destroy(self, handle: "GuestHandle", *, force: bool = False) -> None:
        """Idempotent."""
```

### Types

```python
@dataclass(frozen=True)
class GuestProvisionRequest:
    host_id: str
    name: str                       # VM name; pattern ^[a-z][a-z0-9-]{0,62}$
    arch: str
    distro: str | None              # ubuntu|fedora|omarchy|… for linux
    role: str | None                # lin-devvm: dev|ai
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
    ssh_endpoint: str               # host:port
    state_dir: str                  # e.g. ~/vms/win-devvm
```

## v1 drivers → existing CLIs

| Driver | Delegates to | Hosts |
|---|---|---|
| `linux_libvirt` | `lin-devvm` `provision.sh` / `vm.sh` | `linux-farm-01` (primary), later `proxmox-cp-01` |
| `windows_libvirt` | `win-devvm` libvirt backend | `linux-farm-01` |
| `windows_parallels` | `win-devvm` parallels backend | `apple-ws-01` |
| `freebsd_qemu` | `win-devvm/bsd-vm.sh freebsd` | `apple-ws-01` (arm64), `linux-farm-01` (amd64) |
| `openbsd_qemu` | `win-devvm/bsd-vm.sh openbsd` | same |
| `macos_tart` | Tart images / `cvm` apple_vz CI helpers | `apple-ws-01` |
| `linux_proxmox` | scaffold → `prox-k8s` / cloud-init templates on `proxmox-cp-01` | `proxmox-cp-01` |

## Extensibility

Same registry pattern as orchestrators. Contract suite asserts: provision → wait_ready → ssh `uname` → destroy on a **fake Runner** in unit tests; system tier may opt into live boots behind `--tier system` on linux-farm-01/apple-ws-01 only.
