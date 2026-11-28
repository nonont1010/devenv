# `devenv` Spec Architecture Diagrams (Mermaid)

Companion Mermaid diagrams to [`topology.txt`](topology.txt). For full C4 diagrams, component deep dives, and sequence flows, see [`docs/architecture/`](../../../docs/architecture/diagrams.md).

## Lab Topology (`host_types` Only)

```mermaid
flowchart TB
    SRC["Source Remotes<br/>(GitHub / optional Git mirror)"]
    ENV["Runtime Env Injection<br/>GITHUB_TOKEN, DEVENV_* (never from git)"]
    CP["devenv Control Plane<br/>Config Merge · Capacity Placement<br/>CLI · MCP · scripts/verify.sh"]

    SRC --> CP
    ENV -.-> CP

    H1["apple_silicon_workstation<br/>tart · parallels · docker arm64 · BSD qemu · native macOS"]
    H2["linux_x86_vm_farm<br/>libvirt · docker amd64 · win amd64 · BSD amd64 · local-ci"]
    H3["linux_rolling_workstation<br/>native rolling Linux · docker · light CI"]
    H4["proxmox_control_plane<br/>k8s.default · registry · caches · git mirror"]
    H5["Future host_types<br/>(extensible via config/devenv.yaml)"]

    CP --> H1 & H2 & H3 & H4
    CP -.-> H5
```

## Control Plane Pipeline & Contract Seams

```mermaid
flowchart LR
    CFG["config/devenv.yaml<br/>+ config/devenv.local.yaml"] --> CORE["devenv.core.dispatch"]
    ENV["Process Env / Vault<br/>(secret_refs)"] -.-> CORE
    CORE --> SCHED["Capacity Scheduler<br/>(task_profile -> CapacityProfile)"]
    SCHED --> ORCH["OrchestratorDriver<br/>(deploy / status / logs / exec / destroy)"]
    SCHED --> GUEST["GuestOSDriver<br/>(provision / wait_ready / ssh / destroy)"]
    ORCH & GUEST --> RUNNER["Injected Runner<br/>(cvm / iacforge / *-devvm / kubectl / docker)"]
    RUNNER --> ENVELOPE["DevenvCommandEnvelope<br/>(CLI --json & MCP parity)"]
```
