# Architecture Components

> **Status note:** This page documents the full design. Local FS registry is built — [registry](../user/registry.md); remote Nexus/OCI planned. Trust via mgtls is built — [trust](../user/trust.md). Live system matrix is built (`tests/system/`, opt-in live via `DEVENV_SYSTEM=1`). Not yet built: `build`, `test`, `manage logs|exec`, guest `ssh/provision` commands, keychain/vault secret resolution. Pipeline runner is built — [pipelines](../user/pipelines.md). `deploy`/`manage` dispatch to `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), and `tart` (local macOS host only). See [Architecture → as-built vs planned](../architecture.md#as-built-vs-planned).

This document details the internal subsystems of `devenv`, the contracts separating them, and how plugin drivers and verification gates fit together.

```mermaid
flowchart TB
    subgraph Surfaces["Uniform Surface Layer"]
        CLI["CLI Adapter<br/>devenv &lt;verb&gt; [--json]"]
        MCP["MCP Server Adapter<br/>devenv_* tools"]
        TUI["TUI Adapter<br/>devenv-tui (Textual)"]
        HTTP["HTTP + Web UI<br/>devenv-serve 127.0.0.1"]
    end

    subgraph Core["Control Plane Core (src/devenv/core/)"]
        DISP["Dispatcher<br/>dispatch(Command) -> Envelope"]
        CFG["Config Merger & Validator<br/>devenv.yaml + devenv.local.yaml"]
        SEC["SecretRef Resolver<br/>env / keychain / vault"]
        HOSTS["Host Registry & Doctor<br/>host_types -> HostRecord"]
        TARGETS["Target Registry<br/>BuildTarget catalog"]
        CAP["Capacity Scheduler<br/>task_profile -> placement"]
        PIPE["Pipeline Runner<br/>stages + verify_script"]
    end

    subgraph Plugins["Plugin Registries"]
        ORCH["OrchestratorDriver Registry<br/>src/devenv/orchestrators/"]
        GUEST["GuestOSDriver Registry<br/>src/devenv/guests/"]
    end

    subgraph Gates["Verification & Contracts"]
        VERIFY["scripts/verify.sh<br/>PASS | FAIL gate"]
        CONTRACTS["JSON Schemas &<br/>Contract Test Suites"]
    end

    CLI & MCP & TUI & HTTP --> DISP
    DISP --> CFG & SEC & HOSTS & TARGETS & CAP & PIPE
    PIPE --> ORCH & GUEST & VERIFY
    DISP --> ORCH & GUEST
    CONTRACTS -. "validates" .-> CFG & ORCH & GUEST & DISP
```

---

## 1. Control Plane Core & Uniform Surfaces

Every capability in `devenv` is implemented once in core as `devenv.core.dispatch(Command) -> Envelope`. Surface adapters are thin translators that parse arguments, invoke core dispatch, and serialize the resulting `DevenvCommandEnvelope`.

### Command Surface (v1)

| Core Command | CLI Shape | MCP Tool Example | TUI / HTTP |
|---|---|---|---|
| `hosts` | `devenv hosts list\|probe\|doctor` | `devenv_hosts_list`, `devenv_hosts_probe` | Same verbs → `dispatch`; Web uses lumagrid where applicable |
| `targets` | `devenv targets list\|show` | `devenv_targets_list`, `devenv_targets_show` | Same |
| `guests` | `devenv guests provision\|status\|ssh\|destroy` | `devenv_guests_provision`, `devenv_guests_status` | Same |
| `build` | `devenv build --repo ... --target ...` | `devenv_build` | Same |
| `test` | `devenv test --repo ... --verify ...` | `devenv_test` | Same |
| `deploy` | `devenv deploy --target ... --artifact ...` | `devenv_deploy` | Same |
| `manage` | `devenv manage status\|logs\|exec\|destroy` | `devenv_manage_status`, `devenv_manage_destroy` | Same |
| `pipeline` | `devenv pipeline run\|status` | `devenv_pipeline_run`, `devenv_pipeline_status` | Same |
| `registry` | `devenv registry publish\|pull` | `devenv_registry_publish`, `devenv_registry_pull` | Same |
| `doctor` | `devenv doctor` | `devenv_doctor` | Same |

Adapters: `src/devenv/surfaces/cli.py`, `mcp_server.py`, `tui.py` (Textual), `http_api.py`; Web assets under `web/` (Vite/React/TS, shadcn/ui, lumagrid).

### Surface Parity & Explicit Exclusions

- **Parity contract:** `tests/contract/test_surface_parity.py` (CLI + MCP); `tests/contract/test_http_surface.py` (HTTP). TUI has unit smoke only — interactive, not in full parity matrix.
- **HTTP binding:** `devenv-serve` listens on loopback only (`127.0.0.1`).
- **Explicit exclusions:**
  - Interactive Parallels desktop viewer (`guests view`) is CLI-only because it requires a local macOS GUI session.
  - Apple notarization submission stays gated behind `DEVENV_SIGNING_IDENTITY`; when absent, `sign` returns `missing_tool`.
  - Fork-PR execution on self-hosted GitHub Actions runners is forbidden across all surfaces.

### Command Result Envelope (`envelope.schema.json`)

Every command returns a strict JSON object with no additional properties:

- **Required fields:** `ok` (bool), `command` (str), `host` (executing host ID), `started_at` / `finished_at` (RFC 3339), `exit_code` (0–255).
- **Optional fields:** `data` (command payload), `warnings` (list of strings), `error` (present on failure with `code`, `message`, optional `path`, and `retryable`).
- **Typed error codes:** `invalid_input`, `unknown_host`, `unknown_target`, `unknown_orchestrator`, `unsupported_platform`, `missing_tool`, `dependency_fault`, `timeout`, `authz`, `partial_state`, `internal`.

---

## 2. Host Types & Local Inventory (`host.schema.json`)

Committed configuration never names physical machines. Instead, it defines four abstract **`host_types`** in `config/devenv.yaml`:

| `host_type` | `os_family` | `arch` | Roles | Hypervisors | Container Engines | Orchestrators | Default Pool |
|---|---|---|---|---|---|---|---|
| `apple_silicon_workstation` | `macos` | `arm64` | `workstation`, `apple_ci` | `parallels`, `tart`, `qemu`, `virtualbox` | `docker` | `local_fs`, `docker`, `parallels`, `tart`, `qemu_bsd`, `cvm`, `iacforge` | `large` |
| `linux_x86_vm_farm` | `linux` | `amd64` | `vm_farm`, `cache` | `libvirt`, `qemu`, `proxmox` | `docker`, `podman` | `local_fs`, `docker`, `libvirt`, `qemu_bsd`, `cvm`, `iacforge`, `kubernetes` | `xlarge` |
| `linux_rolling_workstation` | `linux` | `amd64`* | `workstation`, `rolling_linux` | `qemu` | `docker`, `podman` | `local_fs`, `docker`, `cvm`, `iacforge` | `medium` |
| `proxmox_control_plane` | `proxmox` | `amd64` | `control_plane`, `registry`, `k8s_control`, `cache` | `proxmox` | `docker` | `proxmox`, `kubernetes`, `local_fs`, `iacforge`, `docker` | `large` |

*\*`linux_rolling_workstation` defaults to `amd64` and can be overridden to `arm64` in `config/devenv.local.yaml`.*

Concrete host instances (`HostRecord`) are supplied exclusively by gitignored `config/devenv.local.yaml` (or test fixtures under `tests/fixtures/`). Each `HostRecord` binds an inventory `id` (pattern `^[a-z][a-z0-9-]{0,31}$`, e.g., `apple-ws-01`, `linux-farm-01`, `linux-rolling-01`, `proxmox-01`) to a `host_type`, concrete `reach.ssh` (`"local"` or SSH alias), hardware dimensions (`ram_gib`, `cpu_threads`, `capacity_pool`), and observed `capabilities`.

---

## 3. OrchestratorDriver Plugin Layer (`contracts/orchestrator.md`)

An `OrchestratorDriver` realizes deployment and day-2 lifecycle operations for one or more target kinds (`filesystem`, `container`, `vm`, `kubernetes`, `orchestrator_ext`).

```mermaid
classDiagram
    class OrchestratorDriver {
        <<Protocol>>
        +str name
        +str status
        +frozenset~str~ platforms
        +frozenset~str~ required_tools
        +frozenset~str~ target_kinds
        +doctor(host: HostRecord) list~str~
        +deploy(req: DeployRequest) DeployResult
        +status(handle: DeploymentHandle) DeploymentStatus
        +logs(handle: DeploymentHandle, since, tail) str
        +exec(handle: DeploymentHandle, argv, timeout_s) ExecResult
        +destroy(handle: DeploymentHandle, force) None
    }

    class DeployRequest {
        +str target_id
        +str host_id
        +ArtifactRef artifact
        +Mapping config
        +Path workdir
        +bool dry_run
    }

    class DeployResult {
        +DeploymentHandle handle
        +Mapping~str,str~ endpoints
        +tuple~str~ warnings
    }

    class DeploymentHandle {
        +str orchestrator
        +str target_id
        +str host_id
        +str id
        +str created_at
    }

    OrchestratorDriver --> DeployRequest : consumes
    OrchestratorDriver --> DeployResult : returns
    DeployResult *-- DeploymentHandle
```

### v1 Orchestrator Drivers

| Driver | Wraps / Substrate | Primary Target Kinds | Typical Host Types |
|---|---|---|---|
| `local_fs` | `iacforge` local provider / confined copy | `filesystem` (`local.fs`, `darwin.arm64.native`) | Any workstation / farm |
| `docker` | Docker / Podman Engine API or `iacforge` docker | `container` (`*.docker`) | `linux_x86_vm_farm`, `apple_silicon_workstation`, `linux_rolling_workstation` |
| `kubernetes` | `kubectl` using env-supplied kubeconfig | `kubernetes` (`k8s.*`) | `proxmox_control_plane`, `linux_x86_vm_farm` |
| `libvirt` | `lin-devvm` / `win-devvm` libvirt CLIs | `vm` (Linux & Windows amd64 VMs) | `linux_x86_vm_farm` |
| `parallels` | `win-devvm` Parallels backend | `vm` (`windows.arm64.vm`) | `apple_silicon_workstation` |
| `qemu_bsd` | `win-devvm/bsd-vm.sh` | `vm` (FreeBSD & OpenBSD VMs) | `apple_silicon_workstation`, `linux_x86_vm_farm` |
| `tart` | Tart / `cvm` `apple_vz` helpers | `vm` (`darwin.arm64.tart`) | `apple_silicon_workstation` |
| `proxmox` | `pvesh` / `iacforge` Proxmox provider | `vm` (persistent control-plane VMs) | `proxmox_control_plane` |
| `cvm` | `cvm` CLI / MCP | `vm` / sandbox manage path | Workstations & VM farm |
| `iacforge` | Generic `iacforge/v1` `Stack` passthrough | Any `iacforge` provider | Any compatible host type |

### Design & Extensibility Rules

1. **Pure adapters with injected `Runner`:** Following `iacforge` ADR 0003, drivers translate requests into commands and delegate all subprocess/network side effects to an injected `Runner`. Unit and contract tests run against fake runners without shelling out.
2. **Self-describing constraints:** Drivers declare `platforms` and `required_tools`; core never branches on `if platform == ...`.
3. **Zero-fork registration:** Place the module in `src/devenv/orchestrators/<name>.py`, export `DRIVER` and `EXAMPLES: list[DeployRequest]` covering every claimed `target_kinds`, and add one line to `ORCHESTRATOR_MODULES`.
4. **Shared contract suite:** `tests/contract/test_orchestrator_contract.py` auto-discovers every registered driver, verifying `EXAMPLES` presence (`TC-28`), `doctor`, idempotent `deploy` (`TC-14`), idempotent `destroy` (`TC-15`), and `missing_tool` error signaling.

---

## 4. GuestOSDriver Plugin Layer (`contracts/guest-os.md`)

When `BuildTarget.kind == "vm"`, a `GuestOSDriver` owns unattended VM provisioning, readiness waiting, file transfer, snapshotting, and teardown.

```mermaid
classDiagram
    class GuestOSDriver {
        <<Protocol>>
        +str name
        +str os
        +frozenset~str~ arches
        +frozenset~str~ host_backends
        +str status
        +provision(req: GuestProvisionRequest) GuestHandle
        +wait_ready(handle: GuestHandle, timeout_s) None
        +status(handle: GuestHandle) GuestStatus
        +ssh(handle: GuestHandle, argv) ExecResult
        +push(handle: GuestHandle, local, remote) None
        +pull(handle: GuestHandle, remote, local) None
        +checkpoint(handle: GuestHandle, name) None
        +rollback(handle: GuestHandle, name) None
        +destroy(handle: GuestHandle, force) None
    }
```

### v1 Guest OS Drivers

| Driver | Guest OS | Architectures | Delegates To | Typical Host Types |
|---|---|---|---|---|
| `linux_libvirt` | `linux`, `omarchy` | `amd64` | `lin-devvm` (`provision.sh` / `vm.sh`) | `linux_x86_vm_farm` |
| `windows_libvirt` | `windows` | `amd64` | `win-devvm` libvirt backend | `linux_x86_vm_farm` |
| `windows_parallels` | `windows` | `arm64` | `win-devvm` Parallels backend | `apple_silicon_workstation` |
| `freebsd_qemu` | `freebsd` | `arm64`, `amd64` | `win-devvm/bsd-vm.sh freebsd` | `apple_silicon_workstation`, `linux_x86_vm_farm` |
| `openbsd_qemu` | `openbsd` | `arm64`, `amd64` | `win-devvm/bsd-vm.sh openbsd` | `apple_silicon_workstation`, `linux_x86_vm_farm` |
| `macos_tart` | `macos` | `arm64` | Tart / `cvm` `apple_vz` CI helpers | `apple_silicon_workstation` |
| `linux_proxmox` | `linux` | `amd64` | Proxmox cloud-init templates (scaffold) | `proxmox_control_plane` |

Adding a new Linux flavor is a `distro` profile inside `linux_libvirt`; adding a new OS family (such as NetBSD) is a new driver module verified automatically by `tests/contract/test_guest_contract.py`.

---

## 5. Capacity Scheduler (`contracts/capacity.md`)

The capacity scheduler decouples workload intent (`task_profile`) from physical hardware sizing:

1. **Resolve class:** Map `request.task_profile` (e.g., `compile_rust_large`) via `spec.task_profiles` to a `CapacityProfile` (e.g., `large`), or honor an explicit `capacity_id` override.
2. **Enforce smallest-fit:** Never reserve a larger class than requested (e.g., `lint_smoke` always binds `nano`, not `xlarge`).
3. **Filter candidate hosts:** Keep concrete hosts whose free vCPU/RAM meets `vcpu_min` and `ram_gib_min`, whose `roles` intersect `required_roles`, whose `arch` matches the target, and whose `capabilities` support the required orchestrator/guest driver.
4. **Rank & place:** Prefer already-warm local guests → same-arch local host pool reservation (or guest VM sizing) → cloud SKU equivalent map (`aws`, `azure`, `gcp`) when cloud burst is enabled.
5. **Typed fault:** If no candidate can satisfy the request, return `dependency_fault` (`retryable: true` if cloud burst is configured).

See [Capacity & Scheduling](../user/capacity-and-scheduling.md) for the complete `task_profile` and cloud SKU tables.

---

## 6. Secrets & Credential Injection (`contracts/secrets.md`)

`devenv` enforces a hard boundary between committed configuration and runtime credentials:

```mermaid
flowchart LR
    CFG["config/devenv.yaml<br/>secret_refs (env var names only)"] --> VAL{"Config Validator"}
    VAL -- "inline password / token /<br/>PEM / base64 literal" --> REJECT["FAIL: invalid_input<br/>(TC-SEC-02)"]
    VAL -- "valid env / path_env ref" --> RES["SecretRef Resolver"]

    RES --> S1["1. Process Environment<br/>(GITHUB_TOKEN, DEVENV_*)"]
    S1 -- "unset" --> S2["2. Optional OS Keychain<br/>(if keychain: true)"]
    S2 -- "unset" --> S3["3. Optional Vault Broker<br/>(identity-disc-vault / cvm --vault)"]
    S3 -- "unset" --> ERR["Typed Error:<br/>authz or missing_tool"]

    S1 & S2 & S3 -- "resolved" --> INJECT["Stage-Scoped Child Env /<br/>In-Memory Guest Vault /<br/>SSH Agent Forwarding"]
```

- **CLI guard:** Flags accepting literal secrets (such as `--token <value>`) are rejected in favor of `--token-env NAME`.
- **Stage isolation:** Pipeline stages declare `secret_refs: [github_token]`; the runner injects resolved values only into that stage's child environment.
- **Guest hygiene:** Ephemeral guests never receive persistent key files on disk by default; credentials are brokered in memory via `cvm --vault`, SSH agent forwarding, or `mgtls` short-lived certificates.

---

## 7. Verify Gates & Layered Testing

`devenv` standardizes verification for both itself and consumer repositories using `scripts/verify.sh`:

- **One-line contract:** Every run emits a parseable `PASS` or `FAIL` summary line and returns exit code `0` only on full pass.
- **Skipped ≠ passed:** Any skipped check (for example, live Kubernetes or BSD system tests when a host or tool is absent) is explicitly reported as skipped and never counted toward passing assertions.
- **Pipeline integration:** A `PipelineSpec` stage with `type: verify_script` succeeds if and only if the configured `verify` command (e.g., `scripts/verify.sh --quick`) exits `0` with `PASS`.

### Verification Tiers

| Tier | Scope | Runs Without Live Lab? | Examples |
|---|---|---|---|
| `smoke` | Fast CLI & config sanity | Yes | `hosts list` with fixtures, `targets list` |
| `unit` | Schemas, config merge, secret rejection, capacity math, fake-runner drivers | Yes | `TC-07`, `TC-09`, `TC-SEC-02`, `TC-CAP-01` |
| `integration` | Local FS deploy, Docker dry-run, idempotent deploy, pipeline stages | Yes | `TC-04`, `TC-06`, `TC-14` |
| `contract` | Auto-discovered `OrchestratorDriver`, `GuestOSDriver`, CLI/MCP parity | Yes | `TC-20`, `TC-21`, `TC-22`, `TC-28` |
| `security` | Secret leak scan, path traversal confinement, MCP authz | Yes | `TC-12`, `TC-13`, `TC-SEC-01` |
| `stress` / `torture` | Parallel deploys, daemon outage faults, SSH refusal, mid-copy kill | Yes (fakes) | `TC-16`–`TC-19` |
| `perf` | Local probe latency budget (`p95 < 5s`) | Local host | `TC-26` |
| `system` | Opt-in live build matrix, BSD guest boot, Kubernetes dry-run | Requires `devenv.local.yaml` | `TC-23`–`TC-25` |
