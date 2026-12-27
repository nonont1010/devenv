# Running devenv

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

Install, configure, and run every surface. Command shapes below come from the Typer CLI (`devenv --help`) and were exercised against the fictional fixture inventory `tests/fixtures/lab.local.yaml`.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Install](#install)
- [Configuration](#configuration)
- [CLI reference](#cli-reference)
- [MCP server](#mcp-server)
- [HTTP API and web UI (`devenv-serve`)](#http-api-and-web-ui-devenv-serve)
- [TUI (`devenv-tui`)](#tui-devenv-tui)
- [Environment variables](#environment-variables)
- [Exit codes](#exit-codes)
- [Verify the install](#verify-the-install)

## Prerequisites

| Need | Why |
|---|---|
| Python ≥ 3.12 | `pyproject.toml` `requires-python` |
| [`uv`](https://docs.astral.sh/uv/) (recommended) | `uv sync` / `uv run`; `scripts/verify.sh` falls back to `python3 -m pytest` without it |
| Node + npm (optional) | Only to build the web UI in `web/` |
| Substrate tools (optional) | `docker`, `kubectl`, `virsh`, `tart`, `prlctl`, `cvm`, `iacforge`, … — only needed for the matching host capabilities. `devenv doctor` lists what is missing |

## Install

There is no packaged release; install from a checkout.

```bash
git clone https://github.com/nonont1010/devenv.git
cd devenv
cp .env.example .env          # names only; fill values locally, never commit
uv sync --extra dev           # CLI + pytest
```

Optional extras (from `pyproject.toml`):

| Extra | Adds | Needed for |
|---|---|---|
| `dev` | `pytest` | `scripts/verify.sh` |
| `tui` | `textual` | `devenv-tui` |
| `http` | `starlette`, `uvicorn`, `httpx` | `devenv-serve`, HTTP contract tests |
| `ui` | `tui` + `http` | Both |
| `mcp` | *(nothing)* | The MCP server has no SDK dependency |

```bash
uv sync --extra dev --extra ui      # everything except the web bundle
cd web && npm install && npm run build   # optional: produces web/dist
```

Console scripts installed: `devenv`, `devenv-serve`, `devenv-tui`. Run them with `uv run <name>` or activate `.venv`.

> There is no `--local/--global/--prefix` installer; `devenv` runs from the checkout. `--local` on the CLI means "path to the local inventory file", not an install scope.

## Configuration

`devenv` merges two YAML files (details in [manual ch. 2](usermanual/02-configuration-and-secrets.md)):

| File | Committed | Contents |
|---|---|---|
| `config/devenv.yaml` | yes | `host_types`, `targets`, `capacity`, `task_profiles`, `secret_refs` (names), `provisioner`, `tooling`, `policy` |
| `config/devenv.local.yaml` | **no** (gitignored) | concrete `hosts`, SSH `reach`, RAM/CPU, tooling paths |

Without a local file, commands still run but there are no concrete hosts and a `local inventory not found` warning is emitted. To try everything without your own lab, point at the fictional fixture:

```bash
uv run devenv --local tests/fixtures/lab.local.yaml hosts list
```

Global CLI options (accepted before **or after** the subcommand):

| Option | Meaning |
|---|---|
| `--json` / `--no-json` | Print the full command envelope as JSON (default: short human output) |
| `--root DIR` | Repo root containing `config/devenv.yaml` (default: the checkout) |
| `--local FILE` | Path to the local inventory overlay (default: `<root>/config/devenv.local.yaml`) |

## CLI reference

```text
devenv [--json] [--root DIR] [--local FILE] COMMAND ...

  doctor                          Aggregate tool check across all hosts
  deploy                          Deploy an artifact to a target
  hosts {list,probe,doctor}       Host registry
  targets {list,show}             Build targets
  orchestrators list              Orchestrator drivers (+ maturity)
  guests list                     Guest OS drivers (+ maturity)
  manage {status,destroy}         Deployment lifecycle
  provision host                  Host stack provisioning
```

| Command | Key options | Notes |
|---|---|---|
| `devenv hosts list` | — | One host id per line |
| `devenv hosts probe` | `--host ID` **or** `--all` (exactly one required) | Checks `PATH` on the invoking machine; remote hosts get a warning |
| `devenv hosts doctor` | `--host ID` (required) | Same check for one host |
| `devenv targets list` | — | |
| `devenv targets show TARGET_ID` | positional id | e.g. `linux.amd64.docker` |
| `devenv orchestrators list` / `guests list` | — | Use `--json` to see `maturity`, platforms |
| `devenv doctor` | — | Prints `doctor: ok` or `doctor: degraded`; **exit 0 either way** — read `data.ok` |
| `devenv deploy` | `--target ID` `--artifact URI_OR_PATH` (both required); `--kind` (default `file`), `--name`, `--version` (default `0`), `--digest`, `--orchestrator` (default `local_fs`), `--host`, `--dest`, `--dry-run`, `--workdir DIR`, `--port CONTAINER:HOST` (repeatable), `--env KEY=VALUE` (repeatable), `--restart POLICY` (`no`, `on-failure`, `unless-stopped`, `always`), `--config-json JSON` | All ten orchestrators work (all but `local_fs` need `--host local`; `proxmox` is a state-only scaffold). File artifacts get a computed `sha256` digest; other kinds require `--digest`. `--port`, `--env`, `--restart` apply to `docker`; `--config-json` applies to `libvirt`, `parallels`, and `qemu_bsd` (object with `vm_name`, plus optional VM keys), `tart` (`vm_name`, `image`, `ram_mb`, `vcpus`, `force`), `kubernetes` (`namespace`, `name`, `replicas`, `image`, `manifest`, `context`), `proxmox` (`vmid`, `node`, `cores`, `memory_mb`), `cvm` (`task`, `backend`, `agent`, `keep`, `dir`, `budget`, `os`), and `iacforge` (`stack`, `engine`, `yes`) |
| `devenv manage status` | handle: `--handle-json JSON` **or** `--orchestrator --target-id --host-id --id --created-at`; `--workdir DIR` (same value as deploy, for every orchestrator except `local_fs` and `docker`) | Handle comes from `deploy --json` |
| `devenv manage destroy` | same handle options, plus `--force` and `--workdir DIR` | Idempotent |
| `devenv provision host` | `--host ID` (required), `--stack a,b,c`, `--dry-run`, `--force` | Linux hosts only |

Not in the CLI (despite appearing in older design docs): `build`, `test`, `manage logs`, `manage exec`, `guests provision/ssh/...`. Pipeline and local FS registry are available: [pipelines](user/pipelines.md), [registry](user/registry.md). Remote Nexus/OCI is planned. See [Purpose → maturity](purpose.md#maturity-at-a-glance).

## MCP server

Minimal newline-delimited JSON-RPC over stdio (`initialize`, `ping`, `tools/list`, `tools/call`); no MCP SDK needed.

```bash
uv run python -m devenv.surfaces.mcp_server
```

Example client config (any MCP host that launches stdio servers):

```json
{
  "mcpServers": {
    "devenv": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/devenv", "python", "-m", "devenv.surfaces.mcp_server"]
    }
  }
}
```

Quick check:

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | uv run python -m devenv.surfaces.mcp_server
```

Twelve tools, one per dispatch command: `devenv_hosts_list`, `devenv_hosts_probe`, `devenv_hosts_doctor`, `devenv_targets_list`, `devenv_targets_show`, `devenv_orchestrators_list`, `devenv_guests_list`, `devenv_doctor`, `devenv_deploy`, `devenv_manage_status`, `devenv_manage_destroy`, `devenv_provision_host`.

- Results are the same envelope as `--json`; `isError` mirrors `ok == false`.
- Literal `token`/`password` arguments are rejected (`authz`). Pass an env-var *name* instead.
- Optional auth gate: set `DEVENV_MCP_REQUIRE_AUTH=1` and `DEVENV_MCP_TOKEN` on the server; each call must include `auth_token_env` naming a variable that holds the same token. Fails closed when the server token is unset.
- The stdio server uses the default config location; to use another inventory call the CLI/HTTP surface or run from a checkout whose `config/devenv.local.yaml` is that inventory.

## HTTP API and web UI (`devenv-serve`)

```bash
uv sync --extra http
uv run devenv-serve                    # http://127.0.0.1:8787
uv run devenv-serve --port 8799 --local tests/fixtures/lab.local.yaml
```

| Flag | Default |
|---|---|
| `--host` | `127.0.0.1` (**no authentication — keep it on loopback**) |
| `--port` | `8787` |
| `--root`, `--local` | same meaning as CLI; `?root=` / `?local=` query params override per request |

Endpoints:

| Method + path | Purpose |
|---|---|
| `GET /api/health` | `{"ok": true}` |
| `GET /api/tools` | List of MCP tool names |
| `GET /api/hosts` · `/api/targets` · `/api/doctor` · `/api/orchestrators` · `/api/guests` | Convenience reads → envelope |
| `POST /api/command` | Body `{"name": "hosts.list" \| "devenv_hosts_list", "args": {...}}`, `Content-Type: application/json` required |

Invalid input returns HTTP 400 with an error envelope. Non-loopback `Host` headers are rejected and CORS only allows localhost origins.

```bash
curl -s -X POST http://127.0.0.1:8787/api/command \
  -H 'content-type: application/json' \
  -d '{"name":"provision.host","args":{"host_id":"linux-farm-01","dry_run":true}}'
```

The web UI is served from `web/dist` if it exists; otherwise `/` shows a landing page with build instructions (`cd web && npm install && npm run build`).

## TUI (`devenv-tui`)

```bash
uv sync --extra tui
uv run devenv-tui [--root DIR] [--local FILE]
```

Tables for hosts, targets, orchestrators and guests, a doctor view, and target detail on selection. Without `textual` it prints an install hint and exits `2`.

## Environment variables

Names are declared in `config/devenv.yaml`; values live only in your shell or `.env` (gitignored). `.env.example` lists them with empty values.

| Variable | Used by |
|---|---|
| `GITHUB_TOKEN` (alt: `GH_TOKEN`) | `secret_refs.github_token` |
| `DEVENV_REGISTRY_TOKEN` | `secret_refs.registry_token` |
| `DEVENV_SSH_KEY_PATH` | Identity file passed to `ssh -i` by `provision host` |
| `DEVENV_KUBECONFIG` | `kubernetes` driver (path handed to `kubectl` as `KUBECONFIG`) |
| `DEVENV_SIGNING_IDENTITY` | Optional signing identity |
| `DEVENV_CVM_ROOT`, `DEVENV_IACFORGE_ROOT` | `cvm` / `iacforge` drivers |
| `DEVENV_LAB_ALLOW_WRITE` | `1` lets authenticated `devenv-lan` callers do more than read (list, show, doctor, status) |
| `DEVENV_LAB_ALLOW_SPEND` | `1` additionally lets them run `cvm` / `iacforge` deploy and destroy |
| `DEVENV_LIN_DEVVM_ROOT`, `DEVENV_WIN_DEVVM_ROOT` | `libvirt`, `parallels`, `qemu_bsd` drivers and BSD/Windows guests |
| `DEVENV_GHA_VM_RUNNERS_ROOT`, `DEVENV_BUILD_TOOLING_ROOT` | Reserved tooling roots (declared in config; unused so far) |
| `DEVENV_MGTLS_ROOT` | `mgtls` binary or checkout for `trust doctor|sign|verify` |
| `DEVENV_CONTRACTS_DIR` | Override location of the JSON Schemas (default: `spec/.../contracts`) |
| `DEVENV_MCP_REQUIRE_AUTH`, `DEVENV_MCP_TOKEN` | MCP auth gate |

## Exit codes

The process exit code equals `envelope.exit_code`. Typer usage errors (missing/invalid options) also exit `2`.

| Exit | Error code | Typical cause |
|---|---|---|
| 0 | — | Success (including `doctor: degraded`) |
| 2 | `invalid_input` | Bad flag, unknown stack component, missing config, bad artifact |
| 3 | `unknown_host` | Host id not in inventory |
| 4 | `unknown_target` | Target id not in config |
| 5 | `unknown_orchestrator` | Driver name not registered |
| 6 | `unsupported_platform` | e.g. `provision host` on a non-Linux host; `deploy`/`manage` with an orchestrator the local OS cannot run (`parallels` off macOS) |
| 7 | `missing_tool` | Required executable absent |
| 8 | `dependency_fault` | Substrate/SSH failure |
| 9 | `timeout` | Substrate call timed out |
| 10 | `authz` | Literal secret passed, MCP auth failure, SSH publickey denied |
| 11 | `partial_state` | Operation partially applied |
| 70 | `internal` | Unexpected error (message never includes secret values) |

Human output on failure: `error [<code>]: <message>`.

## Verify the install

```bash
scripts/verify.sh --quick     # prints one line, e.g. "PASS 30/30 12s"
uv run devenv --local tests/fixtures/lab.local.yaml doctor
```

Next: [User manual](usermanual/README.md) · [How-to recipes](how-to.md) · [TESTING](TESTING.md).
