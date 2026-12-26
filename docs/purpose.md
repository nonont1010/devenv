# Purpose

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

## Table of Contents

- [The problem](#the-problem)
- [What devenv is](#what-devenv-is)
- [What devenv is not](#what-devenv-is-not)
- [Core tenets](#core-tenets)
- [Maturity at a glance](#maturity-at-a-glance)
- [Threat model](#threat-model)
- [Provenance of claims](#provenance-of-claims)
- [Where to go next](#where-to-go-next)

## The problem

A multi-OS, multi-architecture development lab (Linux, macOS, Windows, BSD, containers, Kubernetes) accumulates per-host scripts, "which machine can build this?" folklore, and one-off CI wiring. Each substrate tool (VM scripts, sandboxes, IaC) is good at its own job, but callers — humans, shell scripts, AI agents — need **one way to ask** "which hosts do I have, which targets can run here, can this work fit, and did the deploy succeed?"

## What devenv is

`devenv` is a **facade lab control plane**: it adds **placement** (abstract `host_type`s, targets, capacity classes) and **uniform surfaces** (one command → one JSON envelope on every surface) *on top of* substrate tools that stay in charge of the real work.

![devenv architecture overview](assets/examples/architecture-overview.svg)

Concretely, today it gives you:

| Capability | What you get |
|---|---|
| Inventory | `devenv hosts list` / `probe` / `doctor` over a merged config (committed baseline + gitignored local overlay) |
| Targets | 14 seed targets in `config/devenv.yaml`, each pointing at an orchestrator and guest driver |
| Drivers | 10 orchestrator drivers and 7 guest-OS drivers (several are beta or scaffold — see [maturity](#maturity-at-a-glance)) |
| Deploy / manage | `deploy`, `manage status`, `manage destroy` through the `local_fs`, `docker` (local daemon), `libvirt` (local host), `kubernetes` (local `kubectl`), `parallels` (local macOS host), `qemu_bsd` (local host), `tart` (local macOS host), and `proxmox` (local Linux host; state-only scaffold) orchestrators |
| Provisioning | `provision host` installs or plans a language toolchain stack on a Linux host |
| Capacity | Capacity classes, task profiles, cloud-SKU guidance, and a smallest-fit `place()` scheduler (library level) |
| Secrets | Secrets referenced **by environment-variable name only**; literals are rejected |
| Surfaces | Typer CLI, stdio MCP server, local HTTP API, Textual TUI, Vite/React web UI — all through `dispatch(Command) -> Envelope` |
| Verification | `scripts/verify.sh` — one-line `PASS`/`FAIL` gate across test tiers |

## What devenv is not

Be direct about scope — this prevents the most common misreading.

- **Not a replacement for Ansible or Terraform.** It does not converge arbitrary fleet state, manage inventories of services, or own cloud accounts. `provision host` installs a small dev-toolchain set, nothing more.
- **Not iacforge.** `iacforge` describes *declarative stacks*; `devenv` can name `iacforge` as an orchestrator (**beta** driver, passthrough to its CLI) but does not re-implement it. If you want declarative infrastructure, use the substrate; if you want one place to ask "what can run where," use `devenv`.
- **Not a hypervisor or VM manager.** VM drivers shell out to sibling tools (`lin-devvm`, `win-devvm`, `parallels`, `tart`, …) through an injectable runner.
- **Not a full CI system.** `devenv pipeline run` and standalone `devenv test` gate on `scripts/verify.sh` **PASS**; `devenv build` produces ArtifactRefs; registry supports local FS and remote OCI backends. It is still a facade, not a hosted CI product (see [maturity](#maturity-at-a-glance)).
- **Not a multi-user service.** HTTP/MCP are local-only, unauthenticated by default (optional token gate for MCP).

## Core tenets

1. **Facade over substrate.** Delegate to mature tools via drivers; never fork or re-implement them.
2. **Contract first.** Orchestrators, guests, envelopes, hosts, targets, and capacity have JSON Schemas / contracts under [`spec/01-software-dev-environment/contracts/`](../spec/01-software-dev-environment/contracts/README.md).
3. **One path, many surfaces.** Every capability is a named `Command` handled by `dispatch`, which never raises and always returns a schema-valid envelope. CLI, MCP, HTTP, TUI and web are thin adapters.
4. **Public-safe by construction.** Committed config names abstract `host_type`s; real hostnames, SSH aliases and paths live only in gitignored `config/devenv.local.yaml`.
5. **Secrets by name.** Config holds env-var *names* (`secret_refs`). Values come from the process environment and never from files, flags, or logs.
6. **Honest failure.** Missing tools are reported as typed `missing_tool` entries, not silently skipped; skips in tests are counted, not hidden.

## Maturity at a glance

| Area | Status | Notes |
|---|---|---|
| Config merge, secret rejection, host/target registry | **Built** | Unit-tested |
| `hosts list/probe/doctor`, `doctor`, `targets list/show`, `orchestrators list`, `guests list` | **Built** | `probe`/`doctor` check `PATH` on the **invoking machine only** — no remote probing |
| `deploy`, `manage status`, `manage destroy` | **Built, `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold)** | Other orchestrators return `dependency_fault` through dispatch today |
| `provision host` | **Built (Linux only)** | apt / pacman / dnf; dry-run supported; live SSH path is covered by fakes, not a CI lab |
| Orchestrators: `local_fs` | **Stable** | |
| Orchestrators: `docker`, `kubernetes`, `libvirt`, `parallels`, `qemu_bsd`, `tart`, `cvm`, `iacforge` | **Beta** | Driver + contract tests with injectable runner; `docker`, `kubernetes`, `libvirt`, `parallels`, `qemu_bsd`, and `tart` are reachable via `deploy`; `cvm` and `iacforge` are not yet |
| Orchestrator: `proxmox` | **Scaffold** | State-only; no live `pvesh` calls. Reachable via `deploy` on a local Linux host; `manage status` reports `unknown` |
| Guests: `linux_libvirt`, `windows_libvirt`, `windows_parallels` | **Stable** | Contract-tested |
| Guests: `freebsd_qemu`, `macos_tart` | **Beta** | |
| Guests: `openbsd_qemu`, `linux_proxmox` | **Scaffold** | |
| Capacity scheduler (`place()`) | **Built, library-only** | No CLI/MCP command yet |
| CLI / MCP / HTTP parity | **Built** | Contract-tested for 7 read-only cases (see [EVIDENCE](EVIDENCE.md)) |
| TUI, web UI | **Built (basic)** | TUI has unit smoke tests only; web is a thin client |
| Pipeline runner (`pipeline run|status`) | **Built** | Verify-gated stages; see [pipelines](user/pipelines.md) |
| Artifact registry (`registry publish|pull`) | **Built (local FS + OCI)** | Local under `target/devenv/registry/`; OCI via `--backend oci`; [user/registry](user/registry.md); [ADR 0002](../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md) |
| Lab discovery catalog (option C) | **Built** | `devenv-lab-catalog` / `devenv_lab_catalog*`; loopback optional auth; LAN requires `DEVENV_LAB_TOKEN`; [user/lab-discovery](user/lab-discovery.md); [ADR 0003](../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md) |
| Full LAN MCP (option B) | **Built** | `devenv-lan` (`:8791`); Bearer `DEVENV_LAB_TOKEN`; full `COMMANDS` |
| Streamable MCP (`/mcp`) | **Built** | JSON-RPC + optional SSE on `devenv-lan` |
| Remote OCI registry backend | **Built** | `--backend oci --base-url …`; token required |
| `build`, `test` as standalone commands | **Built** | `devenv build` / `devenv test` → verify.sh gate |
| `mgtls` trust (`trust doctor|sign|verify`) | **Built** | Env-injected `DEVENV_SIGNING_IDENTITY`; [user/trust](user/trust.md) |
| Live system matrix (`--tier system`) | **Built** | Offline dry-run + opt-in live (`DEVENV_SYSTEM=1`); TC-23–TC-25 |
| Local bootstrap checklist | **Built** | `config/devenv.local.yaml.example`; [bootstrap](user/bootstrap.md) |
| As-built closeout (Tasks 0–14) | **Built** | [as-built](../spec/01-software-dev-environment/as-built.md) |

> Some older pages under [`user/`](user/quickstart.md) and [`architecture/`](architecture/overview.md) describe the *target* design, including planned commands. When they disagree with this table, this table and the [user manual](usermanual/README.md) win.

## Threat model

`devenv` is designed for a **single trusted operator on a private lab network**.

| Threat | Mitigation in code | Residual risk |
|---|---|---|
| Secret committed to git | Config loader rejects literal secret-like values and PEM/AWS/GitHub-token shapes in YAML; `.gitignore` covers `.env`, keys, kubeconfigs; `tests/security/test_no_secrets_in_repo.py` | Operator can still paste a secret in an unscanned file |
| Secret passed on a command line / MCP call | `dispatch` rejects literal `token`/`password` arguments with an `authz` error; pass `*_env` names | Shell history of other tools is out of scope |
| Personal inventory leaks into public docs/config | Abstract `host_types` in committed config; local overlay is gitignored | Human review still needed for new docs |
| Path traversal during deploy | `local_fs` jails writes under the workdir; `PathConfinementError` maps to `invalid_input` (`tests/security/test_path_confine.py`) | Other drivers rely on their substrate tool |
| Exposed HTTP / MCP surface | `devenv-serve` binds `127.0.0.1`, `TrustedHostMiddleware`, loopback-only CORS, JSON-only `POST`; MCP is stdio, optional `DEVENV_MCP_REQUIRE_AUTH=1` token gate | **No authentication on HTTP.** Never bind it to a routable interface |
| Lab catalog off-loopback | Catalog HTTP may bind beyond loopback only with `DEVENV_LAB_TOKEN` (Bearer); loopback stays token-optional | Token theft / weak lab network trust — treat the token like other lab secrets |
| Remote host compromise via provisioning | Installers run as argv lists over `ssh -o BatchMode=yes`; `sudo -n` only; no password prompts | `provision host` pipes upstream installers (`rustup`, `uv`, `goose`) to a shell — trust those upstreams |
| Supply chain of substrate tools | Not addressed | Trust the sibling tools you install |

Out of scope: multi-tenant isolation, remote unauthenticated access, secret storage/rotation, and full CA issuance (devenv wraps `mgtls` for digest sign/verify + doctor; PKI remains in `mgtls`).

## Provenance of claims

Every status above is traceable to something you can run:

- **Command truth:** `devenv --help` and each subcommand's `--help` (Typer) are the CLI reference.
- **Maturity labels:** each driver exposes `maturity`; `devenv orchestrators list` and `devenv guests list` print them (or `--json` for the full record).
- **Behavior truth:** `scripts/verify.sh` — see [TESTING](TESTING.md) and [EVIDENCE](EVIDENCE.md).
- **As-built ledger:** [`spec/01-software-dev-environment/as-built.md`](../spec/01-software-dev-environment/as-built.md).

## Where to go next

- [Architecture hub](architecture.md) — layers and data flow
- [Running](running.md) — install, config, surfaces, exit codes
- [How-to recipes](how-to.md)
- [User manual](usermanual/README.md)
