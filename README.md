![devenv — facade control plane for heterogeneous lab hosts](docs/assets/logo.svg)

**devenv** routes build, test, deploy, manage, and host provisioning across abstract `host_types` by coordinating substrate tools (`cvm`, `iacforge`, `*-devvm`, …) instead of reimplementing them.

**Maturity (v0.1.0+):** Tasks **0–14** closed — control plane, surfaces, provisioner, pipelines, registry (local FS + OCI), mgtls trust, system tier, bootstrap, lab discovery (**C**), LAN MCP/HTTP (**B**, streamable `/mcp`), standalone `build`/`test`. `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold) are dispatchable through `deploy`/`manage`. **Still planned:** the remaining orchestrators via dispatch, keychain/vault, mDNS. See [as-built](spec/01-software-dev-environment/as-built.md), [ADR 0001](spec/01-software-dev-environment/adr/0001-iacforge-boundary.md), [ADR 0002](spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md), [ADR 0003](spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md).

`v0.1.0` · public · [github.com/nonont1010/devenv](https://github.com/nonont1010/devenv) · [GitHub Pages](https://nonont1010.github.io/devenv/)

## Visual showcase

| | |
|:---:|:---:|
| ![Control plane to substrates](docs/assets/examples/architecture-overview.svg) | ![CLI MCP HTTP TUI share one envelope](docs/assets/examples/uniform-surfaces.svg) |
| *Facade over substrates — [architecture](docs/architecture.md).* | *Uniform surfaces — [surfaces contract](spec/01-software-dev-environment/contracts/surfaces.md).* |
| ![task_profile to capacity to host_types](docs/assets/examples/capacity-placement.svg) | ![verify.sh PASS FAIL gate](docs/assets/examples/verify-gate.svg) |
| *Smallest-fit placement — [capacity](docs/user/capacity-and-scheduling.md).* | *One-line verify gate — [TESTING](docs/TESTING.md).* |

## Quick start

```bash
cp .env.example .env          # names only; values stay local
uv sync --extra dev
scripts/verify.sh --quick

uv run devenv --local tests/fixtures/lab.local.yaml hosts list
uv run devenv --local tests/fixtures/lab.local.yaml provision host --host linux-farm-01 --dry-run
```

Bind real machines in gitignored `config/devenv.local.yaml` to the committed `host_types` in [`config/devenv.yaml`](config/devenv.yaml).

## Surfaces

| Surface | Entry | Notes |
|---|---|---|
| **CLI** | `devenv …` | Typer; `--json` → `DevenvCommandEnvelope` |
| **MCP** | `devenv_*` tools | Same verbs as CLI |
| **TUI** | `devenv-tui` | Textual; smoke-tested |
| **HTTP + Web** | `devenv-serve` | `127.0.0.1:8787`; API + `web/dist` |
| **LAN MCP/HTTP** | `devenv-lan` | `:8791`; Bearer off-loopback; full tools ([lab discovery](docs/user/lab-discovery.md)) |

## Documentation

| Read | Path |
|---|---|
| **Docs hub** | [`docs/README.md`](docs/README.md) |
| **Purpose** | [`docs/purpose.md`](docs/purpose.md) |
| **Architecture** | [`docs/architecture.md`](docs/architecture.md) · [`docs/architecture/`](docs/architecture/) |
| **Running** | [`docs/running.md`](docs/running.md) |
| **How-to** | [`docs/how-to.md`](docs/how-to.md) |
| **User manual** | [`docs/usermanual/`](docs/usermanual/README.md) |
| **Testing / Evidence** | [`docs/TESTING.md`](docs/TESTING.md) · [`docs/EVIDENCE.md`](docs/EVIDENCE.md) |
| **Contracts** | [`spec/01-software-dev-environment/`](spec/01-software-dev-environment/) |
| **Pages showcase** | [`docs/index.html`](docs/index.html) → [nonont1010.github.io/devenv](https://nonont1010.github.io/devenv/) |

## devenv vs iacforge

**iacforge** declares and reconciles infrastructure stacks. **devenv** places work on your lab, exposes agent-safe surfaces, and may call iacforge as one orchestrator — it does not replace plan/apply state.

## Invariants

1. **No secrets in git** — only env / `path_env` *names* ([`contracts/secrets.md`](spec/01-software-dev-environment/contracts/secrets.md)).
2. **Abstract inventory in git** — committed config uses `host_types`; concrete hostnames stay in gitignored `config/devenv.local.yaml`.
