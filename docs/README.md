# `devenv` Documentation

`devenv` is a facade control plane that unifies **build, test, deploy, and day-2 management** across heterogeneous local lab host types, containers, VMs, and Kubernetes without reimplementing underlying infrastructure tools (`cvm`, `iacforge`, `lin-devvm`, `win-devvm`, `gha-vm-runners`, `build-tooling`, `mgtls`, and GMAC).

```mermaid
flowchart LR
    subgraph Guides["Documentation Map"]
        direction TB
        ARCH["Architecture Docs<br/>docs/architecture/"]
        USER["Operator Guides<br/>docs/user/"]
        SPEC["Contracts & Schemas<br/>spec/01-software-dev-environment/"]
    end

    subgraph Readers["Start Here By Role"]
        ENG["Platform / Core Engineer"] --> ARCH
        OPS["Lab Operator / Developer"] --> USER
        PLG["Plugin Author"] --> SPEC
    end

    ARCH <--> SPEC
    USER --> ARCH
```

## Architecture Documentation (`docs/architecture/`)

| Document | Contents |
|---|---|
| [System Overview](architecture/overview.md) | System context, core responsibilities, end-to-end data flow, design invariants, and substrate tool delegation |
| [Components](architecture/components.md) | Deep dive into control plane surfaces, `host_types`, `OrchestratorDriver`, `GuestOSDriver`, capacity scheduler, secret injection, and verify gates |
| [C4 & System Diagrams](architecture/diagrams.md) | C4-style Context, Container, and Component Mermaid diagrams, lab topology, and entity-relationship model |
| [Sequence Flows](architecture/sequences.md) | End-to-end Mermaid sequence diagrams for build, test, deploy, manage, secret injection, and capacity placement |

## Operator & User Guides (`docs/user/`)

| Document | Contents |
|---|---|
| [Quickstart](user/quickstart.md) | Operator onboarding path using abstract `host_types`, local overlay setup, host probing, and first build/test/deploy |
| [Configuration & Secrets](user/configuration.md) | `config/devenv.yaml` vs. gitignored `config/devenv.local.yaml`, `.env.example`, `secret_refs`, and validation rules |
| [Capacity & Scheduling](user/capacity-and-scheduling.md) | `task_profile` → `CapacityProfile` → local pool sizing and AWS/Azure/GCP SKU equivalents |
| [Targets, Deploy & Manage](user/targets-and-deploy.md) | Seed target matrix, orchestrators, guest OS drivers, idempotent deploy/destroy, day-2 ops, and plugin extension |

## Contracts & Reference Specifications

Authoritative JSON Schemas and plugin contracts live under [`spec/01-software-dev-environment/`](../spec/01-software-dev-environment/README.md):

| Area | Reference |
|---|---|
| Implementation plan | [`spec/01-software-dev-environment/plan.md`](../spec/01-software-dev-environment/plan.md) |
| Contracts index | [`spec/01-software-dev-environment/contracts/README.md`](../spec/01-software-dev-environment/contracts/README.md) |
| Secrets contract | [`spec/01-software-dev-environment/contracts/secrets.md`](../spec/01-software-dev-environment/contracts/secrets.md) |
| Capacity contract & schema | [`contracts/capacity.md`](../spec/01-software-dev-environment/contracts/capacity.md) · [`capacity.schema.json`](../spec/01-software-dev-environment/contracts/capacity.schema.json) |
| Orchestrator & Guest contracts | [`contracts/orchestrator.md`](../spec/01-software-dev-environment/contracts/orchestrator.md) · [`contracts/guest-os.md`](../spec/01-software-dev-environment/contracts/guest-os.md) |
| Uniform surfaces & envelope | [`contracts/surfaces.md`](../spec/01-software-dev-environment/contracts/surfaces.md) · [`envelope.schema.json`](../spec/01-software-dev-environment/contracts/envelope.schema.json) |
| Host, Target, Artifact, Pipeline schemas | [`host.schema.json`](../spec/01-software-dev-environment/contracts/host.schema.json) · [`target.schema.json`](../spec/01-software-dev-environment/contracts/target.schema.json) · [`artifact.schema.json`](../spec/01-software-dev-environment/contracts/artifact.schema.json) · [`pipeline.schema.json`](../spec/01-software-dev-environment/contracts/pipeline.schema.json) |
| Spec diagrams | [`diagrams/topology.txt`](../spec/01-software-dev-environment/diagrams/topology.txt) · [`diagrams/architecture.md`](../spec/01-software-dev-environment/diagrams/architecture.md) |

## Core Invariants

1. **Public-safe repository:** Committed config (`config/devenv.yaml`) and docs reference abstract `host_types` only. Concrete machine inventory, SSH targets, and local paths belong exclusively in gitignored `config/devenv.local.yaml`.
2. **Environment-only secrets:** Committed files store environment variable *names* (`secret_refs`), never literal tokens, passwords, or private keys.
3. **Facade over substrate:** `devenv` coordinates mature sibling tools (`cvm`, `iacforge`, `lin-devvm`, `win-devvm`, `gha-vm-runners`, `build-tooling`, `mgtls`) through strict plugin contracts rather than forking or reimplementing them.
4. **Uniform surfaces:** Every v1 core command returns the same `DevenvCommandEnvelope` across CLI (`--json`) and MCP tools.
