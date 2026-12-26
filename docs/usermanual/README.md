# devenv User Manual

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Docs hub](../README.md)

A task-by-task manual for operating `devenv`, the facade lab control plane. Every command in these chapters exists in the real CLI and was run against the fictional fixture inventory `tests/fixtures/lab.local.yaml`.

![devenv architecture overview](../assets/examples/architecture-overview.svg)

## Table of Contents

- [Chapters](#chapters)
- [Suggested paths](#suggested-paths)
- [Conventions](#conventions)
- [Maturity at a glance](#maturity-at-a-glance)
- [Related reference](#related-reference)

## Chapters

| # | Chapter | You will learn |
|---|---|---|
| 1 | [Getting started](01-getting-started.md) | Install, `init → verify → first run` |
| 2 | [Configuration and secrets](02-configuration-and-secrets.md) | Committed baseline vs local overlay, `secret_refs`, env vars |
| 3 | [Hosts, targets, capacity](03-hosts-targets-capacity.md) | Inventory, `doctor`/`probe`, seed targets, capacity classes |
| 4 | [Deploy and manage](04-deploy-and-manage.md) | `deploy`, handles, `manage status/destroy`, drivers |
| 5 | [Provisioning](05-provisioning.md) | `provision host`, stacks, SSH trust |
| 6 | [Surfaces: CLI, MCP, TUI, web](06-surfaces-cli-mcp-tui-web.md) | One envelope, five front ends |
| 7 | [Troubleshooting and FAQ](07-troubleshooting-and-faq.md) | Error codes, causes, fixes |

## Suggested paths

- **Evaluating:** [Purpose](../purpose.md) → ch. 1 → ch. 6.
- **Operating a lab:** ch. 1 → 2 → 3 → 5 → 7.
- **Wiring an agent or script:** ch. 6 → ch. 4 → [running.md](../running.md#exit-codes).
- **Contributing a driver:** [Architecture](../architecture.md) → [TESTING](../TESTING.md).

## Conventions

- Commands run from the repo root; prefix with `uv run` unless the virtualenv is active.
- `D` below stands for `uv run devenv --local tests/fixtures/lab.local.yaml`. Use your own `--local` file, or omit it to use `config/devenv.local.yaml`.
- Host ids in examples (`apple-ws-01`, `linux-farm-01`, `linux-rolling-01`, `proxmox-01`) are fictional fixture ids; concrete hostnames never belong in committed files.
- `--json` prints the full command envelope; the exit code is `envelope.exit_code`.

## Maturity at a glance

| Area | Status |
|---|---|
| Inventory, targets, doctor, driver listing | Built |
| `deploy` / `manage` | Built for `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold) |
| `provision host` | Built, Linux only |
| Capacity `place()` | Built as a Python API; no CLI command |
| 10 orchestrators / 7 guests | 1 + 3 stable; most others beta; `proxmox`, `openbsd_qemu`, `linux_proxmox` scaffold |
| `pipeline run|status` | **Built** — verify-gated stages ([pipelines](../user/pipelines.md)) |
| `registry publish|pull` | **Built (local FS)** — [registry](../user/registry.md); remote Nexus/OCI planned |
| `trust doctor|sign|verify` | **Built** — [trust](../user/trust.md) |
| Live system matrix (`--tier system`) | **Built** — offline dry-run; live opt-in `DEVENV_SYSTEM=1` |
| Local bootstrap checklist | **Built** — [bootstrap](../user/bootstrap.md); `config/devenv.local.yaml.example` |
| `build`, `test` | **Planned — not available** |

Full table: [Purpose → maturity](../purpose.md#maturity-at-a-glance).

## Related reference

[Running](../running.md) · [How-to](../how-to.md) · [Testing](../TESTING.md) · [Evidence](../EVIDENCE.md) · [Architecture](../architecture.md)
