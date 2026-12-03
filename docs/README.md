# `devenv` Documentation

[← Back to Project README](../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Source](https://github.com/nonont1010/devenv)

`devenv` is a **facade lab control plane**: placement (host types, targets, capacity) plus uniform surfaces (CLI, MCP, HTTP, TUI, web) over substrate tools such as `cvm`, `iacforge`, `lin-devvm` and `win-devvm`. It is not a replacement for Ansible/Terraform and it does not re-implement its substrate. Read [Purpose](purpose.md) first for the honest scope and a maturity table.

![devenv architecture overview](assets/examples/architecture-overview.svg)

## Table of Contents

- [Reading order](#reading-order)
- [Start here by goal](#start-here-by-goal)
- [Documentation map](#documentation-map)
- [Maturity legend](#maturity-legend)
- [Contracts and reference specs](#contracts-and-reference-specs)
- [Core invariants](#core-invariants)
- [Documentation status notes](#documentation-status-notes)

## Reading order

1. [Purpose](purpose.md) — problem, what it is / is not, maturity, threat model
2. [Architecture](architecture.md) — layers, request lifecycle, as-built vs planned
3. [Running](running.md) — install, config, CLI/MCP/HTTP/TUI, env vars, exit codes
4. [How-to recipes](how-to.md) — copy-pasteable, verified commands
5. [User manual](usermanual/README.md) — seven chapters, task by task
6. [Testing](TESTING.md) and [Evidence](EVIDENCE.md) — how claims are verified

## Start here by goal

| I want to… | Go to |
|---|---|
| Decide whether `devenv` fits | [Purpose](purpose.md) |
| Install and see output in five minutes | [Manual ch. 1](usermanual/01-getting-started.md) |
| Describe my machines without leaking them | [Manual ch. 2](usermanual/02-configuration-and-secrets.md) |
| Understand host types, targets, capacity | [Manual ch. 3](usermanual/03-hosts-targets-capacity.md) |
| Deploy and tear down | [Manual ch. 4](usermanual/04-deploy-and-manage.md) |
| Install a toolchain on a Linux box | [Manual ch. 5](usermanual/05-provisioning.md) |
| Call it from an agent, script, or browser | [Manual ch. 6](usermanual/06-surfaces-cli-mcp-tui-web.md) |
| Fix an error | [Manual ch. 7](usermanual/07-troubleshooting-and-faq.md) |
| Contribute or add a driver | [Architecture](architecture.md), [Testing](TESTING.md), [contracts](../spec/01-software-dev-environment/contracts/README.md) |

## Documentation map

| Page | Contents |
|---|---|
| [`purpose.md`](purpose.md) | Problem, scope, tenets, maturity table, threat model |
| [`architecture.md`](architecture.md) | Hub summary of layers, drivers, surfaces; links to the deep dives |
| [`running.md`](running.md) | Install, config, CLI reference, MCP/HTTP/TUI, env vars, exit codes |
| [`how-to.md`](how-to.md) | Recipes with real commands and expected output |
| [`TESTING.md`](TESTING.md) | `scripts/verify.sh` tiers and contract suites |
| [`EVIDENCE.md`](EVIDENCE.md) | PASS line, parity tests, claim → evidence map |
| [`usermanual/`](usermanual/README.md) | Chapters 1–7 |

### Architecture deep dives (`architecture/`)

| Document | Contents |
|---|---|
| [System Overview](architecture/overview.md) | System context, responsibilities, data flow, design invariants, substrate delegation |
| [Components](architecture/components.md) | Surfaces, `host_types`, `OrchestratorDriver`, `GuestOSDriver`, capacity scheduler, secret injection, verify gates |
| [C4 & System Diagrams](architecture/diagrams.md) | C4 Context/Container/Component Mermaid diagrams, lab topology, entity-relationship model |
| [Sequence Flows](architecture/sequences.md) | Mermaid sequences for build, test, deploy, manage, secrets, capacity placement |

### Operator guides (`user/`)

| Document | Contents |
|---|---|
| [Quickstart](user/quickstart.md) | Operator onboarding with abstract `host_types` |
| [Configuration & Secrets](user/configuration.md) | `devenv.yaml` vs gitignored `devenv.local.yaml`, `secret_refs`, validation |
| [Capacity & Scheduling](user/capacity-and-scheduling.md) | `task_profile` → capacity class → placement; cloud SKU guidance |
| [Targets, Deploy & Manage](user/targets-and-deploy.md) | Seed target matrix, orchestrators, guests, deploy/destroy |
| [Provisioning](user/provisioning.md) | `provision host` stack and SSH reach |
| [Pipelines](user/pipelines.md) | `pipeline run|status`, verify **PASS** gate |
| [Artifact registry](user/registry.md) | Local FS `registry publish|pull`; remote planned |
| [Lab discovery](user/lab-discovery.md) | Catalog HTTP + MCP tools (C); path to full LAN MCP (B) |
| [Trust (mgtls)](user/trust.md) | `trust doctor|sign|verify`; env-injected signing |
| [Bootstrap](user/bootstrap.md) | Copy local example, env, verify gate, host-type checklist |

### Project notes

[`HANDOFF.md`](HANDOFF.md) and [`CHECKPOINT.md`](CHECKPOINT.md) are working notes for contributors.

## Maturity legend

Used consistently across these docs:

| Label | Meaning |
|---|---|
| **Built** | Implemented and covered by offline tests |
| **Stable / Beta / Scaffold** | Driver maturity as reported by `devenv orchestrators list --json` / `guests list --json` |
| **Planned** | Designed (schemas/specs may exist) but not implemented: `build`, `test`, remote Nexus/OCI registry |

## Contracts and reference specs

Authoritative JSON Schemas and plugin contracts live in [`spec/01-software-dev-environment/`](../spec/01-software-dev-environment/README.md):

| Area | Reference |
|---|---|
| Implementation plan | [`plan.md`](../spec/01-software-dev-environment/plan.md) |
| As-built ledger | [`as-built.md`](../spec/01-software-dev-environment/as-built.md) |
| Contracts index | [`contracts/README.md`](../spec/01-software-dev-environment/contracts/README.md) |
| Secrets | [`contracts/secrets.md`](../spec/01-software-dev-environment/contracts/secrets.md) |
| Capacity | [`contracts/capacity.md`](../spec/01-software-dev-environment/contracts/capacity.md) · [`capacity.schema.json`](../spec/01-software-dev-environment/contracts/capacity.schema.json) |
| Orchestrator & guest | [`orchestrator.md`](../spec/01-software-dev-environment/contracts/orchestrator.md) · [`guest-os.md`](../spec/01-software-dev-environment/contracts/guest-os.md) |
| Provisioner | [`provisioner.md`](../spec/01-software-dev-environment/contracts/provisioner.md) |
| Surfaces & envelope | [`surfaces.md`](../spec/01-software-dev-environment/contracts/surfaces.md) · [`envelope.schema.json`](../spec/01-software-dev-environment/contracts/envelope.schema.json) |
| Host / target / artifact / pipeline schemas | [`host`](../spec/01-software-dev-environment/contracts/host.schema.json) · [`target`](../spec/01-software-dev-environment/contracts/target.schema.json) · [`artifact`](../spec/01-software-dev-environment/contracts/artifact.schema.json) · [`pipeline`](../spec/01-software-dev-environment/contracts/pipeline.schema.json) |
| Topology diagram | [`diagrams/topology.txt`](../spec/01-software-dev-environment/diagrams/topology.txt) |

## Core invariants

1. **Public-safe repository:** committed config and docs use abstract `host_types` and fictional fixture ids; concrete inventory lives only in gitignored `config/devenv.local.yaml`.
2. **Environment-only secrets:** config stores env-var *names* (`secret_refs`), never values.
3. **Facade over substrate:** delegate to sibling tools through driver contracts.
4. **Uniform surfaces:** every dispatch command returns the same `DevenvCommandEnvelope` on CLI (`--json`), MCP, and HTTP.

## Documentation status notes

The pages under `architecture/` and `user/` were written against the full design and still mention commands that are **not in the CLI yet** (`build`, `test`, `manage logs|exec`) or backends that are **planned** (remote Nexus/OCI). Local FS `registry publish|pull` and `trust doctor|sign|verify` are built — [user/registry](user/registry.md), [user/trust](user/trust.md). Each design page carries a status note; when anything disagrees with [Purpose → maturity](purpose.md#maturity-at-a-glance), the `devenv --help` output, or the [user manual](usermanual/README.md), the latter win.
