# Architecture Diagrams (C4 & Data Model)

> **Status note:** This page documents the full design. Local FS registry is built — [registry](../user/registry.md); remote Nexus/OCI planned. Trust via mgtls is built — [trust](../user/trust.md). Live system matrix is built (`tests/system/`, opt-in live via `DEVENV_SYSTEM=1`). Not yet built: `build`, `test`, `manage logs|exec`, guest `ssh/provision` commands, keychain/vault secret resolution. Pipeline runner is built — [pipelines](../user/pipelines.md). `deploy`/`manage` dispatch to `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), and `tart` (local macOS host only). See [Architecture → as-built vs planned](../architecture.md#as-built-vs-planned).

This document provides C4-style system diagrams, abstract lab topology, and the core entity-relationship model for `devenv`. All diagrams use abstract `host_types` and never embed personal hostnames, real IP addresses, or secrets.

---

## 1. C4 Level 1 — System Context

Shows how engineers, automation, and AI agents interact with `devenv` and the external systems it orchestrates.

```mermaid
flowchart TB
    classDef person fill:#08427b,stroke:#052e56,color:#ffffff
    classDef system fill:#1168bd,stroke:#0b4884,color:#ffffff
    classDef external fill:#6b7280,stroke:#4b5563,color:#ffffff

    ENG["Software Engineer<br/>[Person]<br/>Builds, tests, deploys, and<br/>operates workloads across targets"]:::person
    AGENT["AI Coding Agent<br/>[Person / Client]<br/>Invokes structured MCP tools<br/>for build, test, and inspect"]:::person
    AUTOMATION["Local CI / Scripts<br/>[Software System]<br/>Runs verify gates and<br/>headless release pipelines"]:::external

    DEVENV["devenv Control Plane<br/>[Software System]<br/>Facade for host inventory, capacity<br/>placement, secret injection, and<br/>multi-target build/test/deploy/manage"]:::system

    VCS["Source Remotes<br/>[External System]<br/>GitHub primary + optional<br/>local Git mirror / GMAC"]:::external
    REGISTRY["Artifact & Package Registry<br/>[External System]<br/>OCI images, SBOMs, checksums,<br/>build caches"]:::external
    LAB["Local Lab Host Fleet<br/>[Infrastructure]<br/>apple_silicon_workstation,<br/>linux_x86_vm_farm,<br/>linux_rolling_workstation,<br/>proxmox_control_plane"]:::external
    SECRETS["Runtime Secret Sources<br/>[External System]<br/>Process Env, OS Keychain,<br/>identity-disc-vault / cvm --vault"]:::external
    CLOUD["Cloud Instance Equivalents<br/>[Optional External]<br/>AWS / Azure / GCP SKU catalog<br/>for capacity guidance & burst"]:::external

    ENG -->|"CLI / TUI / Portal"| DEVENV
    AGENT -->|"MCP (uniform tool schema)"| DEVENV
    AUTOMATION -->|"CLI --json / verify.sh"| DEVENV

    DEVENV -->|"Pull repos, release refs"| VCS
    DEVENV -->|"Publish / pull ArtifactRef"| REGISTRY
    DEVENV -->|"Provision, build, test, deploy"| LAB
    DEVENV -->|"Resolve secret_refs at runtime"| SECRETS
    DEVENV -. "Capacity SKU map / optional burst" .-> CLOUD
```

---

## 2. C4 Level 2 — Container Diagram

Decomposes the `devenv` control plane into its runtime containers, plugin registries, local state stores, and delegated substrate tools.

```mermaid
flowchart TB
    classDef container fill:#2563eb,stroke:#1d4ed8,color:#ffffff
    classDef store fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef substrate fill:#475569,stroke:#334155,color:#ffffff
    classDef config fill:#7c3aed,stroke:#5b21b6,color:#ffffff

    subgraph Callers["Callers"]
        U1["CLI User / CI"]
        U2["MCP Client (AI Agent)"]
        U3["Intranet Portal"]
    end

    subgraph Devenv["devenv Control Plane"]
        subgraph SurfaceTier["Surface Containers"]
            CLI["CLI Container<br/>(Python CLI + --json)"]:::container
            MCP["MCP Server Container<br/>(devenv_* tools)"]:::container
            PORTAL["Portal Plugin Container<br/>(Optional HTTP API)"]:::container
        end

        subgraph CoreTier["Core Control Plane Container"]
            DISP["Command Dispatcher &<br/>Envelope Serializer"]:::container
            CFG["Config Merger &<br/>Schema Validator"]:::container
            SCHED["Capacity Scheduler &<br/>Target Resolver"]:::container
            PIPE["Pipeline Runner &<br/>Verify Gate Adapter"]:::container
            SECRES["SecretRef Resolver<br/>(env / keychain / vault)"]:::container
        end

        subgraph PluginTier["Driver Plugin Containers"]
            ORCH["OrchestratorDriver Registry<br/>local_fs, docker, kubernetes,<br/>libvirt, parallels, qemu_bsd,<br/>tart, proxmox, cvm, iacforge"]:::container
            GUEST["GuestOSDriver Registry<br/>linux_libvirt, windows_libvirt,<br/>windows_parallels, freebsd_qemu,<br/>openbsd_qemu, macos_tart, linux_proxmox"]:::container
        end

        subgraph LocalFiles["Config & Ephemeral State"]
            YAML["config/devenv.yaml<br/>(committed)"]:::config
            LOCALYAML["config/devenv.local.yaml<br/>(gitignored)"]:::config
            STATEDIR[".devenv/<stack>/<driver>/<br/>+ events.jsonl"]:::store
        end
    end

    subgraph Substrate["Delegated Substrate Tools"]
        SUB_VM["lin-devvm & win-devvm"]:::substrate
        SUB_CVM["cvm (sandboxes + --vault)"]:::substrate
        SUB_IAC["iacforge (Stack IaC)"]:::substrate
        SUB_CI["gha-vm-runners / local-ci"]:::substrate
        SUB_BT["build-tooling (host probes)"]:::substrate
        SUB_TLS["mgtls (PKI / trust)"]:::substrate
        SUB_K8S["kubectl / Docker / Tart / pvesh"]:::substrate
    end

    U1 --> CLI
    U2 --> MCP
    U3 -.-> PORTAL

    CLI & MCP & PORTAL --> DISP
    DISP --> CFG & SCHED & PIPE & SECRES
    CFG --> YAML & LOCALYAML
    PIPE --> SCHED & SECRES & ORCH & GUEST
    DISP --> ORCH & GUEST
    DISP --> STATEDIR

    ORCH --> SUB_IAC & SUB_CVM & SUB_K8S & SUB_VM
    GUEST --> SUB_VM & SUB_CVM
    PIPE --> SUB_CI & SUB_TLS
    CFG --> SUB_BT
    SECRES --> SUB_CVM
```

---

## 3. C4 Level 3 — Core Execution & Plugin Seam

Shows the internal components inside the Core Control Plane and how pure driver adapters decouple business logic from subprocess execution via an injectable `Runner`.

```mermaid
flowchart LR
    REQ["Command Input<br/>(CLI args or MCP params)"]

    subgraph Core["devenv.core"]
        VAL["Schema Validator<br/>envelope / host / target /<br/>capacity / pipeline / artifact"]
        MERGE["Config Loader<br/>devenv.yaml <- devenv.local.yaml<br/>+ inline-secret rejection"]
        HREG["HostRegistry<br/>host_types -> concrete HostRecord"]
        TREG["TargetRegistry<br/>BuildTarget lookup"]
        CAP["CapacityScheduler<br/>smallest-fit + candidate rank"]
        SREF["SecretResolver<br/>env -> keychain -> vault"]
        EXEC["Dispatcher"]
        ENVL["EnvelopeBuilder<br/>ok / exit_code / data / error"]
    end

    subgraph Seam["Plugin Contract Seam"]
        DRV["OrchestratorDriver /<br/>GuestOSDriver<br/>(Pure translation + EXAMPLES)"]
        RUN["Runner Interface<br/>RealSubprocessRunner (prod)<br/>FakeRunner (unit/contract tests)"]
    end

    REQ --> EXEC
    EXEC --> MERGE --> VAL
    EXEC --> HREG & TREG
    HREG & TREG --> CAP
    EXEC --> SREF
    CAP & SREF --> DRV
    DRV --> RUN
    RUN --> ENVL
```

---

## 4. Lab Deployment & Host Type Topology

Visual representation of [`spec/01-software-dev-environment/diagrams/topology.txt`](../../spec/01-software-dev-environment/diagrams/topology.txt) using abstract `host_types`. Concrete hostnames and SSH aliases are bound exclusively at runtime from gitignored `config/devenv.local.yaml`.

```mermaid
flowchart TB
    REMOTES["Source Remotes<br/>GitHub Primary · Optional Git Mirror"]
    ENV["Runtime Env Injection<br/>GITHUB_TOKEN, DEVENV_*<br/>(Never Committed)"]
    CP["devenv Control Plane<br/>Config Merge · Capacity Placement<br/>CLI · MCP · scripts/verify.sh"]

    REMOTES --> CP
    ENV -.-> CP

    subgraph H1["apple_silicon_workstation (macos / arm64 · pool: large)"]
        direction TB
        H1R["Roles: workstation, apple_ci"]
        H1W1["darwin.arm64.native (local_fs)"]
        H1W2["darwin.arm64.tart (tart)"]
        H1W3["windows.arm64.vm (parallels)"]
        H1W4["linux.arm64.docker (docker)"]
        H1W5["freebsd.arm64.vm / openbsd.arm64.vm (qemu_bsd)"]
    end

    subgraph H2["linux_x86_vm_farm (linux / amd64 · pool: xlarge)"]
        direction TB
        H2R["Roles: vm_farm, cache"]
        H2W1["linux.amd64.vm.ubuntu / omarchy (libvirt)"]
        H2W2["windows.amd64.vm (libvirt)"]
        H2W3["linux.amd64.docker (docker)"]
        H2W4["freebsd.amd64.vm / openbsd.amd64.vm (qemu_bsd)"]
        H2W5["local-ci & private-repo runners"]
    end

    subgraph H3["linux_rolling_workstation (linux / amd64* · pool: medium)"]
        direction TB
        H3R["Roles: workstation, rolling_linux"]
        H3W1["local.fs (local_fs)"]
        H3W2["docker / podman workloads"]
        H3W3["rolling Linux native validation"]
    end

    subgraph H4["proxmox_control_plane (proxmox / amd64 · pool: large)"]
        direction TB
        H4R["Roles: control_plane, registry, k8s_control, cache"]
        H4W1["k8s.default (kubernetes)"]
        H4W2["Artifact / OCI Registry & Caches"]
        H4W3["Persistent Proxmox VMs & Git Mirror"]
    end

    subgraph H5["Future host_types (Extensible)"]
        direction TB
        H5W1["New arch / GPU / Cloud burst pools"]
    end

    CP --> H1 & H2 & H3 & H4
    CP -.-> H5
```

---

## 5. Core Data Model (Entity-Relationship)

Mirrors [`spec/01-software-dev-environment/data-model.md`](../../spec/01-software-dev-environment/data-model.md) and the contract JSON Schemas.

```mermaid
erDiagram
    HOST_TYPE ||--o{ HOST_RECORD : "instantiated in devenv.local.yaml"
    HOST_TYPE ||--o{ BUILD_TARGET : "preferred_host_types"
    HOST_RECORD ||--o{ GUEST_HANDLE : "hosts"
    HOST_RECORD ||--o{ DEPLOYMENT_HANDLE : "runs"
    BUILD_TARGET }o--|| ORCHESTRATOR_DRIVER : "realized by"
    BUILD_TARGET }o--o| GUEST_OS_DRIVER : "provisions VM via"
    BUILD_TARGET }o--o| TASK_PROFILE : "default_task_profile"
    TASK_PROFILE }o--|| CAPACITY_PROFILE : "maps to"
    PIPELINE_SPEC ||--|{ STAGE : "contains"
    STAGE }o--o| BUILD_TARGET : "targets"
    STAGE }o--o| TASK_PROFILE : "requests"
    STAGE }o--o{ SECRET_REF : "declares"
    STAGE ||--o| ARTIFACT_REF : "produces"
    ARTIFACT_REF ||--o{ DEPLOYMENT_HANDLE : "deployed as"

    HOST_TYPE {
        string name PK
        string os_family
        string arch
        string default_capacity_pool
    }

    HOST_RECORD {
        string id PK
        string host_type FK
        string ssh_reach
        number ram_gib
        int cpu_threads
        string capacity_pool
    }

    BUILD_TARGET {
        string id PK
        string kind
        string os
        string arch
        string orchestrator FK
        string guest_driver FK
    }

    CAPACITY_PROFILE {
        string id PK
        number vcpu_min
        number ram_gib_min
        number disk_gib_min
        bool gpu
    }

    ARTIFACT_REF {
        string digest PK
        string kind
        string name
        string version
        string uri
        string platform
    }

    DEPLOYMENT_HANDLE {
        string id PK
        string orchestrator
        string target_id FK
        string host_id FK
        string created_at
    }
```
