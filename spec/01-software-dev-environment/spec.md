# Spec: Software Development Environment (devenv)

## What

A **unified build / test / deploy / manage control plane** for Non’s lab that:

1. Inventories physical hosts (`apple-ws-01`, `linux-farm-01`, `linux-rolling-01`, `proxmox-cp-01`).
2. Builds and tests software across a declared **target matrix** (local filesystem → containers → VMs → Kubernetes → future orchestrators).
3. Deploys artifacts to those targets with the same command shapes humans, scripts, and agents already use.
4. Extends by **plugin contracts** (new OS guest, new orchestrator) without rewriting the core.

This repo (`devenv`) is the umbrella: contracts, host registry, pipeline definitions, verify gates, and thin adapters over existing tools. It does **not** reimplement `cvm`, `iacforge`, `lin-devvm`, or `win-devvm`.

## Why

Measured pain from the current lab state (2026-11-28):

| Observation | Number / fact |
|---|---|
| GitHub surface area | **~170+** repos under `bsommers` alone; plus `nonont1010`, `nonontic`, `bilism1010` |
| Duplicate mental maps | `build-tooling` catalogs targets; `gha-vm-runners` / `local-ci.sh` run CI; `iacforge` provisions; `cvm` sandboxes — **no single entrypoint** |
| Host survey coverage | `build-tooling` last surveyed **apple-ws-01 only** (2026-11-19); linux-farm-01/linux-rolling-01 probes missing |
| Live VM sprawl on linux-farm-01 | **12** libvirt session domains (`win-devvm` + 9 `lin-*` + `gha-runners` + `bsd1`) managed by sibling scripts with similar but not identical CLIs |
| GHA minutes strategy | Workflows for key repos **disabled**; `local-ci.sh` is the real gate — undocumented as policy |
| Target OS ask | Must cover Mac, Windows, Linux, FreeBSD, OpenBSD, Docker, Kubernetes, local FS — and allow adding more |

## Non-goals

- Replacing GitHub as the primary remote (GitLab mirror is optional disaster/offline path).
- Supporting fork-PR untrusted CI on self-hosted runners (existing `gha-vm-runners` threat model stands).
- Cloud-first multi-region SaaS; cloud providers in `iacforge` remain optional scaffolds.
- Rewriting Tier C security tools; wire them as verify stages.

## Users & surfaces

| Actor | Surfaces (uniform by default) |
|---|---|
| Human engineer | CLI (`devenv`), TUI status, intranet portal plugins |
| Scripts / CI | CLI `--json`, exit codes, `scripts/verify.sh` contract |
| AI agents | MCP tools mirroring every core command; `cvm` / `iacforge` / `mgtls` / `gmac` MCP remain specialized |
| Mobile / LAN | Optional: `andagy` / bilterm fleet for SSH ops (exclusion if parity too costly — see contracts) |

## Success criteria

1. `devenv doctor` reports host readiness for `apple-ws-01`, `linux-farm-01`, `linux-rolling-01`, `proxmox-cp-01` with typed missing-tool lists.
2. `devenv target list` enumerates every ship target in §Contracts; adding a target is a plugin + tests, not a core fork.
3. One recipe builds a reference workload (e.g. `mgtls` or `bilterm`) to: local dir, Docker image, Linux VM, Windows VM, FreeBSD VM, OpenBSD VM, and a Kubernetes Deployment on `proxmox-cp-01` — each via the same `devenv deploy` command shape.
4. `scripts/verify.sh` in this repo gates the control plane; consumer repos keep their own verify scripts and are invoked via `devenv test --repo …`.
5. New orchestrator (e.g. Nomad) and new OS (e.g. NetBSD) can be added by implementing the published contracts without changing dispatcher code.
