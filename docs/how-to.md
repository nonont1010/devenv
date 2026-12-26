# How-to recipes

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

Copy-pasteable recipes. Every command here exists in the Typer CLI and was run against the **fictional** fixture inventory `tests/fixtures/lab.local.yaml` (hosts `apple-ws-01`, `linux-farm-01`, `linux-rolling-01`, `proxmox-01`, all `.invalid`). Substitute your own `--local` file or omit it to use `config/devenv.local.yaml`.

Run from the repo root. Prefix with `uv run` unless the virtualenv is active.

## Table of Contents

- [Set a shorthand](#set-a-shorthand)
- [Discover the CLI](#discover-the-cli)
- [List hosts and check tools](#list-hosts-and-check-tools)
- [Inspect targets](#inspect-targets)
- [List drivers and their maturity](#list-drivers-and-their-maturity)
- [Deploy a file, check it, destroy it](#deploy-a-file-check-it-destroy-it)
- [Provision a toolchain on a Linux host](#provision-a-toolchain-on-a-linux-host)
- [Get machine-readable output](#get-machine-readable-output)
- [Use devenv from an agent (MCP) or HTTP](#use-devenv-from-an-agent-mcp-or-http)
- [Ask where a task would be placed](#ask-where-a-task-would-be-placed)
- [Run the verification gate](#run-the-verification-gate)
- [Publish and pull artifacts (local FS registry)](#publish-and-pull-artifacts-local-fs-registry)
- [Trust doctor / sign / verify (mgtls)](#trust-doctor--sign--verify-mgtls)
- [Not available yet](#not-available-yet)

## Set a shorthand

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"
```

## Discover the CLI

```bash
uv run devenv --help
uv run devenv provision host --help
```

Expected: command list `doctor, deploy, hosts, targets, orchestrators, guests, manage, provision`.

## List hosts and check tools

```bash
$D hosts list
```
```text
apple-ws-01
linux-farm-01
linux-rolling-01
proxmox-01
```

```bash
$D doctor                      # all hosts
$D hosts probe --host linux-farm-01
$D hosts probe --all
$D hosts doctor --host proxmox-01
```
```text
doctor: degraded
  apple-ws-01: missing_tools=VBoxManage,cvm,iacforge,prlctl,tart
  linux-farm-01: missing_tools=cvm,iacforge
  ...
```

Your output depends on what is installed on **the machine running `devenv`**: probes use `PATH` on the invoking host, and hosts whose `reach.ssh` is not `local` carry a warning saying so. `doctor: degraded` still exits `0`; test `data.ok` in `--json`.

`--host` and `--all` are mutually exclusive and one is required (`hosts probe` exits `2` otherwise). Unknown id → `error [unknown_host]`, exit `3`.

## Inspect targets

```bash
$D targets list
$D targets show linux.amd64.docker
$D --json targets show linux.amd64.docker
```

`targets show` returns `kind`, `os`, `arch`, `orchestrator`, `preferred_host_types`, and `default_task_profile`. Unknown id → exit `4`.

## List drivers and their maturity

```bash
$D orchestrators list                       # names
$D --json orchestrators list | jq -r '.data.orchestrators[] | "\(.name)\t\(.maturity)"'
$D --json guests list         | jq -r '.data.guests[] | "\(.name)\t\(.maturity)"'
```

No `jq`? Use `python3 -c 'import sys,json; ...'` on the same JSON.

## Deploy a file, check it, destroy it

Eight orchestrators are reachable through `deploy` today: `local_fs` (copies the artifact into a jailed workdir), `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`; cluster via `config.context`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold). See the examples below the table.

```bash
echo hello > /tmp/devenv-demo.txt
W=$(mktemp -d)

# 1. Dry run: no files written
$D deploy --target local.fs --artifact /tmp/devenv-demo.txt --dry-run --workdir "$W"

# 2. Real deploy, capture the handle
$D --json deploy --target local.fs --artifact /tmp/devenv-demo.txt --workdir "$W" > /tmp/deploy.json
H=$(jq -c .data.handle /tmp/deploy.json)

# 3. Status, then destroy (destroy is idempotent)
$D manage status  --handle-json "$H"     # handle id=... phase=running healthy=True
$D manage destroy --handle-json "$H"     # destroyed handle id=...
$D manage destroy --handle-json "$H"     # same result, exit 0
$D manage status  --handle-json "$H"     # phase=stopped healthy=False
```

Discrete handle flags work too: `--orchestrator --target-id --host-id --id --created-at` (all required together).

Common errors:

| Input | Result |
|---|---|
| `--orchestrator cvm` | `error [dependency_fault]: orchestrator 'cvm' is not yet supported via dispatch; available: docker, kubernetes, libvirt, local_fs, parallels, proxmox, qemu_bsd, tart`, exit `8` |
| `--orchestrator parallels` on Linux | `error [unsupported_platform]: orchestrator 'parallels' runs on darwin only; this machine is linux`, exit `6` (also for `--dry-run`) |
| non-file artifact (`oci://...`) without `--digest` | usage error, exit `2` |
| `--target nope` | `unknown_target` is only raised by `targets show`; `deploy` records whatever id you pass for `local_fs` |

Deploy a container with `docker` (local daemon only: `--host` must be `local` or `localhost`, otherwise `invalid_input` on `host_id`). It requires `--kind oci_image`, an `oci://` URI or `name:version`, and an explicit `--digest`. `--dry-run` prints the planned `docker run` command in warnings and never runs docker:

```bash
$D deploy --target web --orchestrator docker --kind oci_image --artifact oci://registry.example/app:1.0 --name app --version 1.0 --digest sha256:<64 hex> --port 8080:18080 --env MODE=dev --dry-run
```

Deploy a VM with `libvirt` (local host only: `--host` must be `local` or `localhost`, otherwise `invalid_input` on `host_id`). Point `DEVENV_LIN_DEVVM_ROOT` at the `lin-devvm` checkout (or `DEVENV_WIN_DEVVM_ROOT` for Windows guests); if unset, the command returns `missing_tool`. `--config-json` is a JSON object and must include `vm_name`. `--dry-run` never runs the scripts:

```bash
export DEVENV_LIN_DEVVM_ROOT=/path/to/lin-devvm
$D deploy --target linux.dev --orchestrator libvirt --kind vm_image --artifact https://images.example/ubuntu-base.qcow2 --name ubuntu-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "dev1", "guest": "ubuntu", "ram_mb": 8192}' --dry-run
```

Deploy a FreeBSD VM with `qemu_bsd` (Linux or macOS) or a Windows VM with `parallels` (macOS only). Both are local host only and use the same `--config-json` keys as `libvirt`; the default guest is `freebsd` for `qemu_bsd` and `windows11` for `parallels`. Both read the script root from `DEVENV_WIN_DEVVM_ROOT` (`missing_tool` if unset). On an OS the driver does not support, the command returns `unsupported_platform` (exit `6`), dry-run included:

```bash
export DEVENV_WIN_DEVVM_ROOT=/path/to/win-devvm
$D deploy --target freebsd.dev --orchestrator qemu_bsd --kind vm_image --artifact https://images.example/freebsd-base.qcow2 --name freebsd-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "bsd1", "ram_mb": 2048}' --dry-run
$D deploy --target windows.dev --orchestrator parallels --kind vm_image --artifact https://images.example/windows11-base.qcow2 --name windows11-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "win1"}' --dry-run   # macOS only
```

## Provision a toolchain on a Linux host

`provision host` installs (or plans) the default stack `rust, go, java, python`; optional components are `c, cpp, csharp, goose`.

```bash
$D provision host --host linux-farm-01 --dry-run
$D provision host --host linux-farm-01 --stack rust,go --dry-run
$D provision host --host linux-farm-01 --stack python --force      # re-run installer even if present
$D --json provision host --host linux-farm-01 --dry-run | jq '.data.components'
```

Each component reports `ok`, `planned`, `skipped` (already installed), or `failed` — **a `failed` component does not change the exit code**, so inspect `data.components` in automation. `--dry-run` still runs read-only probes (distro detection, `which`) on the host but installs nothing.

| Input | Result |
|---|---|
| macOS/other non-Linux host | `unsupported_platform`, exit `6` |
| `--stack bogus` | `invalid_input` listing valid ids, exit `2` |
| SSH key not authorized | `authz` "SSH publickey denied", exit `10` — see [manual ch. 5](usermanual/05-provisioning.md#ssh-trust) |

## Get machine-readable output

```bash
$D --json hosts list
$D hosts list --json              # global flags may follow the subcommand
$D --json doctor | jq '.data.ok, .data.hosts[].missing_tools'
```

Every envelope has `ok`, `command`, `host`, `started_at`, `finished_at`, `exit_code`, `warnings`, and `data` or `error`.

## Use devenv from an agent (MCP) or HTTP

```bash
# MCP: list tools over stdio
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | uv run python -m devenv.surfaces.mcp_server

# HTTP (needs: uv sync --extra http)
uv run devenv-serve --port 8799 --local tests/fixtures/lab.local.yaml &
curl -s localhost:8799/api/health
curl -s -X POST localhost:8799/api/command -H 'content-type: application/json' \
     -d '{"name":"hosts.list","args":{}}'
kill %1
```

See [running.md](running.md#mcp-server) for MCP client config and the auth gate.

## Ask where a task would be placed

Capacity placement is a Python API today (no CLI command):

```bash
uv run python - <<'PY'
from pathlib import Path
from devenv.core.config import load_config
from devenv.core.hosts import build_hosts
from devenv.core.capacity import place

cfg = load_config(Path("."), local_path=Path("tests/fixtures/lab.local.yaml"))
p = place("unit_fast", build_hosts(cfg).list(), cfg)
print(p.capacity_id, p.host_id)      # micro linux-rolling-01
PY
```

![capacity placement](assets/examples/capacity-placement.svg)

## Run a pipeline

```bash
$D pipeline run pipelines/devenv-self.yaml
$D --json pipeline status devenv-self
```

`verify_script` stages pass only when the process exits 0 **and** stdout contains `^PASS`. Details: [pipelines](user/pipelines.md).

## Run the verification gate

```bash
scripts/verify.sh --quick                      # smoke + unit
scripts/verify.sh --tier smoke,unit,integration,contract,security
scripts/verify.sh --list                       # stage<TAB>tier
scripts/verify.sh --only unit:test_dispatch
scripts/verify.sh --status                     # last one-line result
```

Output is exactly one line, `PASS 30/30 12s` or `FAIL 1/30: unit:test_x -> target/verify/<stage>/fail.txt`. Details: [TESTING](TESTING.md).

![verify gate](assets/examples/verify-gate.svg)

## Publish and pull artifacts (local FS registry)

```bash
$D registry publish /tmp/devenv-demo.txt --name demo --version 1.0.0
$D registry pull demo --dest /tmp/demo-out --version 1.0.0
```

State lives under `target/devenv/registry/` (blobs + refs). Token optional for local FS unless `require_token`. Full guide: [user/registry](user/registry.md). Remote Nexus/OCI is planned ([ADR 0002](../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md)).

## Trust doctor / sign / verify (mgtls)

```bash
# Requires DEVENV_MGTLS_ROOT (or mgtls on PATH) and DEVENV_SIGNING_IDENTITY for sign/verify
$D trust doctor
$D trust sign --digest sha256:$(printf 'x' | sha256sum | awk '{print $1}') --scheme ad_hoc
```

Full guide: [user/trust](user/trust.md). Aggregate `doctor` also reports a soft `trust` section.

## Not available yet

These appear in older design pages but are **not** CLI commands today: `devenv build`, `devenv test`, `devenv manage logs|exec`, `devenv guests provision|ssh`. Do not script against them. Pipeline: [pipelines](user/pipelines.md). Local FS registry: [registry](user/registry.md). Trust: [trust](user/trust.md). Status: [Purpose → maturity](purpose.md#maturity-at-a-glance).
