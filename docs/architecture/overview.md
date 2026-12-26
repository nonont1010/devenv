# System Overview

> **Status note:** This page documents the full design. Local FS registry is built — [registry](../user/registry.md); remote Nexus/OCI planned. Trust via mgtls is built — [trust](../user/trust.md). Live system matrix is built (`tests/system/`, opt-in live via `DEVENV_SYSTEM=1`). Not yet built: `build`, `test`, `manage logs|exec`, guest `ssh/provision` commands, keychain/vault secret resolution. Pipeline runner is built — [pipelines](../user/pipelines.md). `deploy`/`manage` dispatch to `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), and `tart` (local macOS host only). See [Architecture → as-built vs planned](../architecture.md#as-built-vs-planned).

`devenv` is a **facade control plane** for multi-architecture, multi-OS software development environments. It provides one consistent command surface (CLI, JSON automation, MCP) over an existing ecosystem of specialized infrastructure tools, abstracting physical machines into portable **host types** and scheduling workloads by **capacity profile**.

## 1. Problem & Architectural Approach

Development labs that target Linux, macOS, Windows, FreeBSD, OpenBSD, Docker, and Kubernetes commonly accumulate disconnected scripts, per-host mental maps, and ad-hoc CI invocations. `devenv` resolves this through a **contract-first facade**:

- **No monolith rewrite:** Proven substrate tools (`cvm`, `iacforge`, `lin-devvm`, `win-devvm`, `gha-vm-runners`, `build-tooling`, `mgtls`, GMAC) retain ownership of low-level provisioning, sandboxing, and trust.
- **Public-safe config separation:** Committed configuration (`config/devenv.yaml`) models abstract `host_types`, `targets`, `capacity`, `task_profiles`, and `secret_refs` (names only). Concrete hostnames, SSH aliases, and checkout paths live in gitignored `config/devenv.local.yaml`.
- **Plugin extensibility:** Adding a new orchestrator (for example Nomad or Podman quadlets) or a new guest OS (for example NetBSD or a custom Linux distribution) requires implementing one driver contract and registering it — never modifying core dispatch logic.

## 2. System Context

```mermaid
flowchart TB
    subgraph Actors["Callers"]
        DEV["Human Engineer<br/>CLI / TUI / Portal"]
        CI["Scripts & Local CI<br/>CLI --json / verify.sh"]
        AGENT["AI Coding Agent<br/>MCP Tools"]
    end

    subgraph Env["Runtime Credential & Tool Env (Never in Git)"]
        ENVVARS["Process Env / Keychain / Vault<br/>GITHUB_TOKEN, DEVENV_*"]
    end

    subgraph ControlPlane["devenv Control Plane"]
        SURFACES["Uniform Surfaces<br/>CLI | MCP | Optional HTTP Portal"]
        CORE["Core Engine<br/>Config Merge · Dispatcher · Capacity Scheduler · Pipeline Runner"]
        PLUGINS["Plugin Registries<br/>OrchestratorDrivers · GuestOSDrivers"]
        SURFACES --> CORE --> PLUGINS
    end

    subgraph Substrate["Delegated Infrastructure Substrate"]
        CVM["cvm<br/>Agent sandboxes & vault"]
        IAC["iacforge<br/>Declarative Stack IaC"]
        DEVVM["lin-devvm / win-devvm<br/>Linux, Windows, BSD guests"]
        GHA["gha-vm-runners / local-ci<br/>Private-repo & local CI"]
        BT["build-tooling<br/>Host capability probes"]
        MGTLS["mgtls<br/>Local PKI & trust"]
    end

    subgraph Hosts["Abstract Host Types (Bound via devenv.local.yaml)"]
        H1["apple_silicon_workstation<br/>macOS arm64 · workstation, apple_ci"]
        H2["linux_x86_vm_farm<br/>Linux amd64 · vm_farm, cache"]
        H3["linux_rolling_workstation<br/>Linux rolling · workstation, rolling_linux"]
        H4["proxmox_control_plane<br/>Proxmox amd64 · control_plane, registry, k8s_control, cache"]
    end

    DEV --> SURFACES
    CI --> SURFACES
    AGENT --> SURFACES
    ENVVARS -. "env-only injection" .-> CORE

    PLUGINS --> CVM
    PLUGINS --> IAC
    PLUGINS --> DEVVM
    PLUGINS --> GHA
    CORE --> BT
    CORE --> MGTLS

    CVM & IAC & DEVVM & GHA & BT & MGTLS --> H1 & H2 & H3 & H4
```

## 3. End-to-End Data Flow

Every `devenv` command follows a deterministic pipeline from request ingestion to structured output and telemetry:

```mermaid
flowchart LR
    subgraph Inputs["1. Inputs & Config Merge"]
        YAML["config/devenv.yaml<br/>(committed generic profile)"]
        LOCAL["config/devenv.local.yaml<br/>(gitignored concrete hosts)"]
        ENV["Process Environment<br/>(secrets & tool roots)"]
        CMD["Command Request<br/>(CLI / MCP / Pipeline)"]
    end

    subgraph Core["2. Core Control Plane"]
        MERGE["Config Merger &<br/>Schema Validator"]
        SECRETS["SecretRef Resolver<br/>(rejects inline literals)"]
        PLACE["Target & Capacity<br/>Scheduler"]
        DISPATCH["Command Dispatcher"]
    end

    subgraph Execution["3. Plugin & Substrate Execution"]
        ORCH["OrchestratorDriver<br/>deploy / status / logs / exec / destroy"]
        GUEST["GuestOSDriver<br/>provision / ssh / checkpoint / destroy"]
        RUNNER["Injected Runner<br/>(real subprocess or test fake)"]
    end

    subgraph Outputs["4. Outputs & State"]
        STATE[".devenv/<stack>/<driver>/<br/>(gitignored runtime state)"]
        EVENTS["Telemetry Events<br/>.devenv/events.jsonl or MQTT"]
        ENVELOPE["DevenvCommandEnvelope<br/>(ok, exit_code, data, warnings, error)"]
    end

    YAML --> MERGE
    LOCAL --> MERGE
    ENV --> SECRETS
    CMD --> DISPATCH
    MERGE --> DISPATCH
    DISPATCH --> SECRETS
    DISPATCH --> PLACE
    PLACE --> ORCH
    PLACE --> GUEST
    SECRETS -. "stage-scoped env" .-> RUNNER
    ORCH --> RUNNER
    GUEST --> RUNNER
    RUNNER --> STATE
    DISPATCH --> EVENTS
    DISPATCH --> ENVELOPE
```

### Flow Walkthrough

1. **Configuration merge & validation:** `config/devenv.yaml` is loaded first and overlaid with gitignored `config/devenv.local.yaml` (if present). Every section is validated against JSON Schemas (`host`, `target`, `capacity`, `pipeline`, `artifact`). Any inline secret literal (`password`, `token`, `private_key`, PEM blocks) fails validation immediately.
2. **Secret resolution:** Commands or pipeline stages declare logical `secret_refs` (for example `github_token`, `registry_token`). Values are resolved strictly at runtime from process environment variables, optional OS keychain, or vault brokers — never from git.
3. **Target & capacity placement:** Given a `BuildTarget` (e.g., `linux.amd64.vm.ubuntu`) and `task_profile` (e.g., `system_e2e`), the scheduler selects the smallest sufficient `CapacityProfile`, matches `preferred_host_types` against concrete hosts in the local inventory, checks free resources and capabilities, and selects the best host or reports a typed `dependency_fault`.
4. **Driver execution via `Runner`:** Core delegates execution to a registered `OrchestratorDriver` or `GuestOSDriver`. Drivers are pure translators that invoke external tools through an injectable `Runner` interface, enabling deterministic contract tests without shelling out.
5. **Structured response & events:** Every invocation emits a schema-validated `DevenvCommandEnvelope` containing `ok`, `command`, `host`, timestamps, `exit_code`, `data`, `warnings`, and typed `error` (when `ok: false`). Pipeline stage transitions also record events to `.devenv/events.jsonl` (or an optional MQTT topic `devenv/events`).

## 4. Substrate Delegation Matrix

`devenv` intentionally wraps existing specialized tools rather than duplicating them:

| Substrate Tool | Ownership & Capability | How `devenv` Integrates |
|---|---|---|
| `cvm` | Agent sandboxes, multi-backend VMs, `--vault` secret broker | `cvm` orchestrator driver; memory-only secret brokering for guests; `apple_vz` helpers |
| `iacforge` | Declarative `iacforge/v1` `Stack` provisioning across local, Docker, Proxmox, and cloud | `iacforge` passthrough driver; provider adapter design pattern (ADR 0003) |
| `lin-devvm` | Unattended Linux libvirt VM provisioning (`provision.sh` / `vm.sh`) | `linux_libvirt` guest driver & `libvirt` orchestrator |
| `win-devvm` | Windows (libvirt/Parallels) & BSD (`bsd-vm.sh`) VM lifecycle | `windows_libvirt`, `windows_parallels`, `freebsd_qemu`, `openbsd_qemu` drivers |
| `gha-vm-runners` | Ephemeral local CI (`local-ci.sh`) and private-repo self-hosted GHA runners | Pipeline test/build runners; policy enforces private repos only |
| `build-tooling` | Host capability probing and toolchain inventory | Feeds `devenv hosts probe` and `devenv doctor` checks |
| `mgtls` | Local CA, certificate issuance, and artifact/service trust | Trust setup and `mgtls` signature scheme in `ArtifactRef` |
| GMAC | Multi-source Git repository management | Source synchronization alongside primary GitHub remotes |

### iacforge boundary

Durable declarative infra (Stack YAML → plan/apply/destroy/import) is owned by **iacforge**. **devenv** places work on hosts and may call iacforge through the `iacforge` orchestrator driver; it does not embed a second IaC engine. Imperative `docker` / `libvirt` drivers are lab convenience (beta); preferred path for reproducible stacks is iacforge. See [ADR 0001](../../spec/01-software-dev-environment/adr/0001-iacforge-boundary.md).

## 5. Key Architectural Invariants

- **Zero secrets in git:** Enforced by `.gitignore`, schema validation rejecting inline credentials, CLI flag rules (`--token-env`, never literal `--token`), and automated repository security scans (`TC-SEC-01`–`TC-SEC-04`).
- **Zero personal hostnames in public artifacts:** Committed YAML and documentation use `host_types` (`apple_silicon_workstation`, `linux_x86_vm_farm`, `linux_rolling_workstation`, `proxmox_control_plane`) exclusively.
- **Smallest-fit capacity scheduling:** The scheduler always chooses the smallest `CapacityProfile` that satisfies a `task_profile` (for example `lint_smoke` → `nano`, never over-allocating `xlarge`).
- **Idempotent lifecycle operations:** Repeated `deploy` calls with the same `ArtifactRef` digest and config digest produce the same handle (no-op or atomic replace). Repeated `destroy` calls succeed as a no-op if already torn down.
- **No silent skips:** Missing host tools produce typed `missing_tool` errors; skipped verification tests are explicitly counted and never reported as passed.
- **Workdir confinement:** Filesystem drivers confine state and output paths under `.devenv/<stack>/` and reject path traversal attempts.

## 6. Explicit Non-Goals

- Replacing GitHub as the primary Git remote (self-hosted Git mirrors remain optional disaster/offline paths).
- Running untrusted fork PRs on self-hosted GitHub Actions runners (self-hosted runners are restricted to private repositories).
- Mandating cloud accounts or SaaS control planes (AWS/Azure/GCP instance mappings act as portable capacity equivalents and optional future burst targets).
- Rewriting mature hypervisor scripts, sandbox runtimes, or security scanners.

## Related Documents

- [Components](components.md) — Detailed breakdown of every subsystem and contract.
- [C4 & System Diagrams](diagrams.md) — Visual architecture views (Context, Container, Component, Topology, ER).
- [Sequence Flows](sequences.md) — Step-by-step execution traces.
- [Configuration & Secrets](../user/configuration.md) — Practical setup for `devenv.yaml` and `devenv.local.yaml`.
