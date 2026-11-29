# Targets, Deploy & Day-2 Management

> **Status note:** Parts of this page describe planned features (`build`, `test`, registry, `manage logs|exec`, keychain/vault). Pipeline runner is built — [pipelines](pipelines.md). See [Purpose → maturity](../purpose.md#maturity-at-a-glance) and the [user manual](../usermanual/README.md) for what is built.

`devenv` ships software across filesystems, containers, Linux/Windows/macOS/BSD virtual machines, and Kubernetes using a single target catalog and uniform `deploy` / `manage` commands.

```mermaid
flowchart LR
    subgraph Targets["BuildTarget Matrix (config/devenv.yaml)"]
        T_FS["Filesystem<br/>local.fs · darwin.arm64.native"]
        T_OCI["Containers<br/>linux.{amd64,arm64}.docker"]
        T_LIN["Linux VMs<br/>linux.amd64.vm.{ubuntu,omarchy}"]
        T_WIN["Windows VMs<br/>windows.{amd64,arm64}.vm"]
        T_MAC["macOS VMs<br/>darwin.arm64.tart"]
        T_BSD["BSD VMs<br/>{freebsd,openbsd}.{amd64,arm64}.vm"]
        T_K8S["Kubernetes<br/>k8s.default"]
    end

    subgraph Drivers["OrchestratorDriver + GuestOSDriver"]
        D_FS["local_fs"]
        D_DOC["docker"]
        D_LIB["libvirt + linux_libvirt / windows_libvirt"]
        D_PAR["parallels + windows_parallels"]
        D_TART["tart + macos_tart"]
        D_BSD["qemu_bsd + {freebsd,openbsd}_qemu"]
        D_K8S["kubernetes (kubectl)"]
    end

    subgraph HostTypes["Preferred host_types"]
        H_MAC["apple_silicon_workstation"]
        H_FARM["linux_x86_vm_farm"]
        H_ROLL["linux_rolling_workstation"]
        H_PROX["proxmox_control_plane"]
    end

    T_FS --> D_FS --> H_MAC & H_FARM & H_ROLL
    T_OCI --> D_DOC --> H_FARM & H_MAC
    T_LIN --> D_LIB --> H_FARM
    T_WIN --> D_LIB
    T_WIN --> D_PAR --> H_MAC
    T_MAC --> D_TART --> H_MAC
    T_BSD --> D_BSD --> H_MAC & H_FARM
    T_K8S --> D_K8S --> H_PROX
```

---

## 1. Seed Target Matrix (`config/devenv.yaml`)

All 14 committed targets validate against [`target.schema.json`](../../spec/01-software-dev-environment/contracts/target.schema.json) and bind to abstract `preferred_host_types`:

| Target ID | Kind | OS | Arch | Orchestrator | Guest Driver | Preferred `host_types` | Default `task_profile` |
|---|---|---|---|---|---|---|---|
| `local.fs` | `filesystem` | `any` | `any` | `local_fs` | — | `apple_silicon_workstation`, `linux_x86_vm_farm`, `linux_rolling_workstation` | — |
| `linux.amd64.docker` | `container` | `linux` | `amd64` | `docker` | — | `linux_x86_vm_farm` | `unit_fast` |
| `linux.arm64.docker` | `container` | `linux` | `arm64` | `docker` | — | `apple_silicon_workstation` | — |
| `linux.amd64.vm.ubuntu` | `vm` | `linux` (`ubuntu`) | `amd64` | `libvirt` | `linux_libvirt` | `linux_x86_vm_farm` | `system_e2e` |
| `linux.amd64.vm.omarchy` | `vm` | `omarchy` | `amd64` | `libvirt` | `linux_libvirt` | `linux_x86_vm_farm` | — |
| `windows.amd64.vm` | `vm` | `windows` | `amd64` | `libvirt` | `windows_libvirt` | `linux_x86_vm_farm` | `compile_release_matrix` |
| `windows.arm64.vm` | `vm` | `windows` | `arm64` | `parallels` | `windows_parallels` | `apple_silicon_workstation` | — |
| `darwin.arm64.native` | `filesystem` | `macos` | `arm64` | `local_fs` | — | `apple_silicon_workstation` | `compile_rust_large` |
| `darwin.arm64.tart` | `vm` | `macos` | `arm64` | `tart` | `macos_tart` | `apple_silicon_workstation` | — |
| `freebsd.arm64.vm` | `vm` | `freebsd` | `arm64` | `qemu_bsd` | `freebsd_qemu` | `apple_silicon_workstation` | — |
| `freebsd.amd64.vm` | `vm` | `freebsd` | `amd64` | `qemu_bsd` | `freebsd_qemu` | `linux_x86_vm_farm` | — |
| `openbsd.arm64.vm` | `vm` | `openbsd` | `arm64` | `qemu_bsd` | `openbsd_qemu` | `apple_silicon_workstation` | — |
| `openbsd.amd64.vm` | `vm` | `openbsd` | `amd64` | `qemu_bsd` | `openbsd_qemu` | `linux_x86_vm_farm` | — |
| `k8s.default` | `kubernetes` | `linux` | `any` | `kubernetes` | — | `proxmox_control_plane` | `system_e2e` |

Inspect targets at any time:

```bash
devenv targets list
devenv targets show windows.amd64.vm --json
```

---

## 2. Orchestrator Drivers

| Orchestrator | Wraps | Target Kinds | Typical Required Tools |
|---|---|---|---|
| `local_fs` | `iacforge` local provider / confined copy | `filesystem` | host filesystem only |
| `docker` | Docker / Podman Engine or `iacforge` docker | `container` | `docker` or `podman` |
| `kubernetes` | `kubectl` (kubeconfig via `DEVENV_KUBECONFIG`) | `kubernetes` | `kubectl` |
| `libvirt` | `lin-devvm` & `win-devvm` libvirt CLIs | `vm` | `virsh`, `qemu-system-x86_64` |
| `parallels` | `win-devvm` Parallels backend | `vm` | `prlctl` (macOS arm64) |
| `qemu_bsd` | `win-devvm/bsd-vm.sh` | `vm` | `qemu-system-aarch64` / `qemu-system-x86_64` |
| `tart` | Tart / `cvm` `apple_vz` helpers | `vm` | `tart` (macOS arm64) |
| `proxmox` | `pvesh` / `iacforge` Proxmox provider | `vm` | `pvesh` / Proxmox API |
| `cvm` | `cvm` CLI / MCP (agent sandboxes) | `vm` | `cvm` |
| `iacforge` | Generic `iacforge/v1` `Stack` passthrough | any `iacforge` provider | `iacforge` |

Before deploying, `devenv` runs `driver.doctor(host)` to verify prerequisites. If a required binary is missing or you target an incompatible host type (such as requesting `parallels` on `linux_x86_vm_farm`), `devenv` returns `missing_tool` or `unsupported_platform` rather than silently skipping.

---

## 3. Deploying Artifacts (`devenv deploy`)

Every deployment takes a target ID and a content-addressed **`ArtifactRef`** (`kind`, `name`, `version`, `digest: sha256:...`, optional `uri`, `platform`, `signatures`, `sbom_uri`).

```bash
# Dry-run: validate target, config, and placement without mutating the host
devenv deploy \
  --target linux.amd64.docker \
  --artifact oci://registry.example.invalid/app:1.2.0 \
  --dry-run

# Deploy to local filesystem (confined under .devenv/<stack>/)
devenv deploy \
  --target local.fs \
  --artifact file:///tmp/build/app-dist

# Deploy to Kubernetes (uses DEVENV_KUBECONFIG from process env)
devenv deploy \
  --target k8s.default \
  --artifact oci://registry.example.invalid/app:1.2.0
```

### Deployment Guarantees

- **Idempotency (`TC-14`):** Re-running `devenv deploy` with the same `ArtifactRef` digest and config digest returns the existing `DeploymentHandle` (no-op or atomic replace).
- **Workdir confinement (`TC-12`):** Local filesystem deploys confine state and output paths under `.devenv/<stack>/<driver>/` and reject path traversal attempts (`..` escapes).
- **Fault reporting:** Daemon outages, SSH refusals, or interrupted copies return typed `dependency_fault` or `partial_state` errors inside a schema-valid `DevenvCommandEnvelope`.

---

## 4. Day-2 Workload Management (`devenv manage`)

Every successful deploy yields an opaque `DeploymentHandle` (`orchestrator`, `target_id`, `host_id`, `id`, `created_at`) that powers uniform day-2 operations:

| Command | Action | Notes |
|---|---|---|
| `devenv manage status --handle <id>` | Query live workload phase & health | Returns `pending \| running \| degraded \| failed \| stopped \| unknown`, `healthy` bool, and driver `raw` details |
| `devenv manage logs --handle <id> [--since ...] [--tail 200]` | Stream or fetch workload logs | Defaults to last 200 lines |
| `devenv manage exec --handle <id> -- <cmd...>` | Execute a command inside the deployment | Respects `--timeout-s` (default `120`) and returns `exit_code`, `stdout`, `stderr` |
| `devenv manage destroy --handle <id> [--force]` | Tear down workload and clean handle state | **Idempotent (`TC-15`):** succeeds as a no-op if already destroyed |

---

## 5. Guest VM Lifecycle (`devenv guests`)

For targets with `kind: vm`, operators can also manage underlying guest VMs directly through the `GuestOSDriver` seam:

```bash
# Provision an unattended Linux VM on linux_x86_vm_farm
devenv guests provision --target linux.amd64.vm.ubuntu --name dev-ubuntu-01

# Check readiness & SSH endpoint
devenv guests status --name dev-ubuntu-01

# Execute a command over SSH
devenv guests ssh --name dev-ubuntu-01 -- uname -a

# Tear down idempotently
devenv guests destroy --name dev-ubuntu-01
```

Underlying `GuestOSDriver` adapters also expose `push`, `pull`, `checkpoint`, and `rollback` primitives for clean test snapshots and artifact transfer. By policy, secrets are never persisted onto ephemeral guest disks by default; use `cvm --vault`, SSH agent forwarding, or `mgtls`.

---

## 6. Extending Targets, Orchestrators, or Guest OSes

`devenv` is designed so you never fork core dispatch to add a runtime or operating system:

```mermaid
flowchart LR
    A["1. Implement Protocol<br/>OrchestratorDriver or GuestOSDriver"] --> B["2. Inject Runner<br/>No direct subprocess calls in unit tests"]
    B --> C["3. Export DRIVER + EXAMPLES<br/>Register in module registry"]
    C --> D["4. Add BuildTarget<br/>in config/devenv.yaml"]
    D --> E["5. Run Contract Suite<br/>scripts/verify.sh --tier contract"]
```

- **Add a new orchestrator** (e.g., Nomad, Docker Swarm, Podman quadlets): implement `OrchestratorDriver` in `src/devenv/orchestrators/<name>.py`, export `DRIVER` and `EXAMPLES`, register in `ORCHESTRATOR_MODULES`, and verify with `tests/contract/test_orchestrator_contract.py` (see [`contracts/orchestrator.md`](../../spec/01-software-dev-environment/contracts/orchestrator.md)).
- **Add a new Linux distro:** add a `distro` profile inside `linux_libvirt` and declare a new `BuildTarget` entry.
- **Add a new guest OS family** (e.g., NetBSD): implement `GuestOSDriver` in `src/devenv/guests/<name>.py`, register it, and verify with `tests/contract/test_guest_contract.py` (see [`contracts/guest-os.md`](../../spec/01-software-dev-environment/contracts/guest-os.md)).
