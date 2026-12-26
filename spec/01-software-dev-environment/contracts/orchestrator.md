# Contract: OrchestratorDriver

An **orchestrator** realizes `deploy`, `status`, `logs`, `exec`, `destroy` for one or more targets. Adding Kubernetes alternatives (Nomad, Docker Swarm, Podman quadlets, systemd-nspawn farms, cloud Run) is **one driver module + registry line + contract tests** — same shape as `iacforge` ADR 0003.

## Interface (normative)

```python
from typing import Protocol, Mapping, Any
from pathlib import Path

class OrchestratorDriver(Protocol):
    name: str                          # e.g. "local_fs", "docker", "kubernetes", "libvirt", "proxmox"
    status: str                        # "stable" | "beta" | "scaffold"
    platforms: frozenset[str]          # host OS families that can run this driver
    required_tools: frozenset[str]     # e.g. {"kubectl"}, {"docker"}, {"virsh"}
    target_kinds: frozenset[str]       # subset of filesystem|container|vm|kubernetes|orchestrator_ext

    def doctor(self, host: "HostRecord") -> list[str]:
        """Return human-readable missing prerequisites (empty = ready). Pure of side effects beyond probing PATH."""

    def deploy(self, req: "DeployRequest") -> "DeployResult":
        """Create or update the workload on the target. Idempotent for identical ArtifactRef + config digest."""

    def status(self, handle: "DeploymentHandle") -> "DeploymentStatus":
        ...

    def logs(self, handle: "DeploymentHandle", *, since: str | None = None, tail: int = 200) -> str:
        ...

    def exec(self, handle: "DeploymentHandle", argv: list[str], *, timeout_s: int = 120) -> "ExecResult":
        ...

    def destroy(self, handle: "DeploymentHandle", *, force: bool = False) -> None:
        """Best-effort teardown; must not raise if already gone (idempotent destroy)."""
```

### Request / result types

```python
@dataclass(frozen=True)
class DeployRequest:
    target_id: str
    host_id: str
    artifact: "ArtifactRef"          # see artifact.schema.json
    config: Mapping[str, Any]        # driver-validated; unknown keys = error
    workdir: Path                    # host-local state dir under .devenv/<stack>/
    dry_run: bool = False

@dataclass(frozen=True)
class DeploymentHandle:
    orchestrator: str
    target_id: str
    host_id: str
    id: str                          # opaque per-driver (container id, release name, vm name, …)
    created_at: str                  # RFC3339

@dataclass(frozen=True)
class DeployResult:
    handle: DeploymentHandle
    endpoints: Mapping[str, str]     # e.g. {"ssh": "127.0.0.1:2222", "http": "http://…"}
    warnings: tuple[str, ...] = ()

@dataclass(frozen=True)
class DeploymentStatus:
    phase: str                       # pending|running|degraded|failed|stopped|unknown
    healthy: bool
    message: str
    raw: Mapping[str, Any]           # driver-specific, non-normative

@dataclass(frozen=True)
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str
```

### Status accuracy

`status` reports `running` only when the backend confirms it at call time; a local state record alone is not enough. When the backend cannot be asked, the phase is `unknown` and `healthy` is false. A driver whose successful deploy does not leave something running declares `DEPLOYED_STATUS` (`cvm`: a completed task is `stopped` and healthy; `iacforge`: `unknown`, no live check).

## Initial drivers (v1)

| name | Wraps | Targets |
|---|---|---|
| `local_fs` | `iacforge` `local` provider / plain copy | `local.fs` |
| `docker` | Docker/Podman Engine API or `iacforge` docker | `*.docker` |
| `kubernetes` | `kubectl` against kubeconfig from `prox-k8s` on `proxmox-cp-01` | `k8s.*` |
| `libvirt` | `lin-devvm` / `win-devvm` CLIs on linux-farm-01 | Linux/Windows amd64 VMs |
| `parallels` | `win-devvm` Parallels backend on apple-ws-01 | Windows arm64 VM |
| `qemu_bsd` | `win-devvm/bsd-vm.sh` | FreeBSD / OpenBSD |
| `tart` | Tart / `cvm` apple_vz helpers on apple-ws-01 | clean macOS guests |
| `proxmox` | `pvesh` / existing HCL via `iacforge` extension later | persistent VMs on `proxmox-cp-01` |
| `cvm` | `cvm` CLI/MCP | agent sandboxes (manage path) |
| `iacforge` | generic passthrough for stacks already expressed as `Stack` YAML | any iacforge provider |

## Extensibility rule

1. Implement `OrchestratorDriver` in `src/devenv/orchestrators/<name>.py`.
2. Export `DRIVER` instance; register in `ORCHESTRATOR_MODULES`.
3. Provide `EXAMPLES: list[DeployRequest]` covering every `target_kinds` claim.
4. Shared suite `tests/contract/test_orchestrator_contract.py` auto-discovers drivers (like `iacforge` `test_adapter_contract.py`).
5. No `if platform == …` in core; put constraints in `platforms` / `required_tools`.
6. Driver **must not** shell out inside unit tests — inject a `Runner` (ADR 0003 pattern).

## Forbidden

- Drivers that mutate global git config or host SSH keys without an explicit `ManageRequest` flag.
- Silent skip when a tool is missing — return `missing_tool` in the envelope.
- Non-idempotent `deploy` for identical digests (must no-op or replace atomically).
