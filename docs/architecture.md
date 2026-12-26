# Architecture

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

This page is the **hub**: it summarizes the as-built design and links into the detailed pages under [`architecture/`](architecture/overview.md). Those pages also describe planned parts of the design; the [status column](#as-built-vs-planned) here is authoritative.

## Table of Contents

- [Layered model](#layered-model)
- [Request lifecycle](#request-lifecycle)
- [Layers in detail](#layers-in-detail)
- [As-built vs planned](#as-built-vs-planned)
- [Orchestrator and guest drivers](#orchestrator-and-guest-drivers)
- [Config, hosts and targets](#config-hosts-and-targets)
- [Capacity placement](#capacity-placement)
- [Uniform surfaces and the envelope](#uniform-surfaces-and-the-envelope)
- [Verification layer](#verification-layer)
- [Design invariants](#design-invariants)
- [Deep-dive pages](#deep-dive-pages)

## Layered model

![devenv architecture overview](assets/examples/architecture-overview.svg)

```text
 CLI  MCP(stdio)  HTTP API  TUI  Web UI        <- surfaces (thin adapters)
              \     |     /
          dispatch(Command) -> Envelope         <- single core path, never raises
   config merge · hosts · targets · doctor · capacity · provisioner
              |                    |
      OrchestratorDriver     GuestOSDriver      <- plugin registries
              |                    |
   docker kubectl virsh tart prlctl cvm iacforge lin-devvm win-devvm ...   <- substrate (external)
```

Source layout (`src/devenv/`):

| Path | Role |
|---|---|
| `core/` | `dispatch.py` (command table), `config.py` (merge + secret checks), `hosts.py`, `targets.py`, `doctor.py`, `capacity.py`, `envelope.py`, `errors.py`, `schema.py` |
| `surfaces/` | `cli.py` (Typer), `mcp_server.py`, `http_api.py` (Starlette), `tui.py` (Textual) |
| `orchestrators/` | One module per driver plus `registry.py`, `runner.py` (injectable command runner), `types.py` |
| `guests/` | One module per guest-OS driver plus `registry.py`, `types.py` |
| `provision/` | Linux toolchain stack installer (`linux.py`, `stack.py`, `runner_ssh.py`) |
| `web/` | Vite + React + TypeScript SPA served by `devenv-serve` when built |

## Request lifecycle

1. A surface parses input into `Command(name, args)` (for example `hosts.list`, `deploy`, `provision.host`).
2. `dispatch` rejects literal `token`/`password` arguments (`authz`), loads and merges config lazily, and runs the handler.
3. Any exception is mapped to a typed `DevenvError`; the result is **always** a `DevenvCommandEnvelope` validated against `envelope.schema.json`.
4. The surface prints it (`--json` prints the full envelope) and exits with `envelope.exit_code`.

Deeper sequence diagrams: [`architecture/sequences.md`](architecture/sequences.md).

## Layers in detail

| Layer | Responsibility | Detail |
|---|---|---|
| Surfaces | Parse, call `dispatch`, render. No business logic. | [`architecture/components.md`](architecture/components.md) §1 |
| Core | Config merge, registries, doctor, capacity, error mapping | [`architecture/components.md`](architecture/components.md) |
| Drivers | Translate a contract call (`deploy/status/logs/exec/destroy`, guest `provision/ssh/...`) into a substrate tool call through an injectable `Runner` | [`spec/.../orchestrator.md`](../spec/01-software-dev-environment/contracts/orchestrator.md), [`guest-os.md`](../spec/01-software-dev-environment/contracts/guest-os.md) |
| Substrate | Real work (VMs, containers, sandboxes, IaC) | External tools; not part of this repo |
| Verification | `scripts/verify.sh` tiers and contract suites | [TESTING](TESTING.md) |

## As-built vs planned

| Area | Status |
|---|---|
| `dispatch` command table: `hosts.*`, `targets.*`, `orchestrators.list`, `guests.list`, `doctor`, `deploy`, `manage.*`, `provision.host`, `pipeline.run|status`, `registry.publish|pull` (16 commands) | **Built** |
| CLI, MCP stdio server (16 tools), HTTP API, TUI, web UI | **Built** |
| `deploy` / `manage` through `local_fs`, `docker` (local daemon), `libvirt` (local host), `kubernetes` (local `kubectl`), `parallels` (local macOS host), `qemu_bsd` (local host), `tart` (local macOS host), and `proxmox` (local Linux host; state-only scaffold) | **Built** — other orchestrators raise `dependency_fault` via dispatch; a local OS the driver does not support raises `unsupported_platform` |
| 10 orchestrator drivers, 7 guest drivers | **Built as modules**; maturity per driver (stable/beta/scaffold) |
| Capacity catalog + `place()` | **Built** at library level; not a dispatch command |
| Pipeline runner (`pipeline run|status`, verify-gated stages) | **Built** — see [user/pipelines](user/pipelines.md); [ADR 0001](../spec/01-software-dev-environment/adr/0001-iacforge-boundary.md) |
| `registry.publish|pull` (local FS) | **Built** — `target/devenv/registry/`; [user/registry](user/registry.md); [ADR 0002](../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md) |
| Lab discovery catalog (option C) | **Built** — [user/lab-discovery](user/lab-discovery.md); [ADR 0003](../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md) |
| Full LAN MCP (option B / `devenv.mcp.lan`) | **Planned** — authenticated LAN; full `COMMANDS` |
| `build`, `test`, guest `ssh/provision/...` commands | **Planned** — appear in older design docs; not in the CLI |
| Remote Nexus/OCI registry | **Planned** |
| `mgtls` trust (`trust doctor|sign|verify`) | **Built** — [user/trust](user/trust.md) |
| Live system matrix (`tests/system/`, TC-23–25) | **Built** — offline dry-run; live opt-in `DEVENV_SYSTEM=1` |
| Local bootstrap (`devenv.local.yaml.example` + checklist) | **Built** — [user/bootstrap](user/bootstrap.md) |
| Milestone as-built (Tasks 0–14) | **Built** — [as-built](../spec/01-software-dev-environment/as-built.md) |
| Remote `hosts probe` | **Not built** — probe checks `PATH` on the invoking machine and warns for non-local hosts |

## Orchestrator and guest drivers

Drivers are registered one line each in `orchestrators/registry.py` and `guests/registry.py`; adding one never touches `dispatch`.

| Orchestrator | Maturity | Facade over |
|---|---|---|
| `local_fs` | stable | Jailed file copy (dispatch-reachable, along with `docker`, `libvirt`, `kubernetes`, `parallels`, `qemu_bsd`, `tart`, and `proxmox`) |
| `docker` | beta | `docker` CLI (dispatchable; local daemon only) |
| `kubernetes` | beta | `kubectl` (kubeconfig via `DEVENV_KUBECONFIG`; dispatchable through the local `kubectl`) |
| `libvirt` | beta | `lin-devvm` / `win-devvm` (dispatchable; local host only) |
| `parallels` | beta | `win-devvm` with `HYPERVISOR=parallels` (dispatchable; local macOS host only) |
| `qemu_bsd` | beta | `win-devvm` with `GUEST=freebsd` (dispatchable; local host only) |
| `tart` | beta | `tart` CLI (dispatchable; local macOS host only) |
| `cvm` | beta | `cvm` CLI |
| `iacforge` | beta | `iacforge` CLI |
| `proxmox` | scaffold | State-only; no live `pvesh` (dispatchable; local Linux host only) |

| Guest driver | Maturity |
|---|---|
| `linux_libvirt`, `windows_libvirt`, `windows_parallels` | stable |
| `freebsd_qemu`, `macos_tart` | beta |
| `openbsd_qemu`, `linux_proxmox` | scaffold |

`devenv orchestrators list` and `devenv guests list` print the live registry. See [How-to](how-to.md#list-drivers-and-their-maturity).

## Config, hosts and targets

- `config/devenv.yaml` (committed): abstract `host_types`, 14 `targets`, `capacity`, `task_profiles`, `secret_refs`, `provisioner`, `tooling`, `policy`.
- `config/devenv.local.yaml` (gitignored): concrete `hosts` bound to a `host_type`, SSH `reach`, RAM/CPU, tooling paths. Merged over the baseline; lists of `{id: ...}` items merge by `id`.
- Literal secrets in either file are rejected at load time.

Details: [user manual ch. 2](usermanual/02-configuration-and-secrets.md), [ch. 3](usermanual/03-hosts-targets-capacity.md).

## Capacity placement

![capacity placement](assets/examples/capacity-placement.svg)

`task_profile` → capacity class (`nano` … `2xlarge`, `gpu_small`, `gpu_large`) → smallest host that fits by role, arch, and free vCPU/RAM → else cloud SKU guidance (opt-in) → else `dependency_fault`. Cloud SKUs are guidance, not dependencies. See [`architecture/diagrams.md`](architecture/diagrams.md) and [`user/capacity-and-scheduling.md`](user/capacity-and-scheduling.md).

## Uniform surfaces and the envelope

![uniform surfaces](assets/examples/uniform-surfaces.svg)

| Surface | Entry point | Notes |
|---|---|---|
| CLI | `devenv` | `--json` prints the envelope; process exit code = `envelope.exit_code` |
| MCP | `python -m devenv.surfaces.mcp_server` | Newline-delimited JSON-RPC over stdio; no MCP SDK dependency; optional token gate |
| HTTP | `devenv-serve` | Loopback only, no auth; `POST /api/command`, `GET /api/{hosts,targets,doctor,orchestrators,guests}` |
| TUI | `devenv-tui` | Textual; same `dispatch` |
| Web | served from `web/dist` by `devenv-serve` | Build with `npm run build` in `web/` |

Envelope fields: `ok`, `command`, `host`, `started_at`, `finished_at`, `exit_code`, `warnings`, and either `data` or `error{code,message,path?,retryable}`. Error codes and their exit codes are in [running.md](running.md#exit-codes).

## Verification layer

![verify gate](assets/examples/verify-gate.svg)

`scripts/verify.sh` runs pytest per file ("stage"), grouped into tiers (`smoke`, `unit`, `integration`, `contract`, `security`, `torture`, plus reserved `system`, `perf`, `stress`), and prints exactly one `PASS n/m Ns` or `FAIL ...` line. See [TESTING](TESTING.md) and [EVIDENCE](EVIDENCE.md).

## Design invariants

1. Committed files contain abstract `host_type`s only — no personal hostnames, IPs, or paths.
2. Secrets are environment-variable names, never values.
3. `dispatch` never raises; every surface returns the same envelope.
4. Drivers reach the outside world only through an injectable `Runner`; `dry_run` never touches it.
5. Missing tools surface as typed errors/entries, never silent skips.

## Deep-dive pages

| Page | Contents |
|---|---|
| [`architecture/overview.md`](architecture/overview.md) | Context, data flow, invariants, substrate delegation |
| [`architecture/components.md`](architecture/components.md) | Surfaces, host types, drivers, capacity, secrets, verify gates |
| [`architecture/diagrams.md`](architecture/diagrams.md) | C4 and entity-relationship Mermaid diagrams |
| [`architecture/sequences.md`](architecture/sequences.md) | Build / test / deploy / manage / placement sequences |
| [`../spec/01-software-dev-environment/`](../spec/01-software-dev-environment/README.md) | Contracts, schemas, plan, as-built ledger |
| [`../spec/.../adr/0001-iacforge-boundary.md`](../spec/01-software-dev-environment/adr/0001-iacforge-boundary.md) | devenv ↔ iacforge boundary (no duplicate plan/apply) |
