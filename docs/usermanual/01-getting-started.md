# 1. Getting Started

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [Next: Configuration →](02-configuration-and-secrets.md)

## Table of Contents

- [What you need](#what-you-need)
- [Install](#install)
- [Initialize config](#initialize-config)
- [Verify](#verify)
- [First run](#first-run)
- [Try it with your own host](#try-it-with-your-own-host)
- [Optional surfaces](#optional-surfaces)
- [Next steps](#next-steps)

## What you need

Python ≥ 3.12 and (recommended) [`uv`](https://docs.astral.sh/uv/). Substrate tools (`docker`, `kubectl`, `virsh`, `tart`, `prlctl`, `cvm`, `iacforge`, …) are optional; `devenv doctor` tells you which ones your hosts' declared capabilities expect.

There is no packaged release or installer: run from a checkout. Flags like `--global` / `--prefix` do not exist; the CLI's `--local FILE` selects your inventory file, not an install scope.

## Install

```bash
git clone https://github.com/nonont1010/devenv.git
cd devenv
uv sync --extra dev          # CLI + pytest
```

Without `uv`: `python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'`.

## Initialize config

```bash
cp .env.example .env         # names only; values stay local (gitignored)
```

`config/devenv.yaml` (committed) already defines four abstract host types, 14 targets, capacity classes, and secret *names*. Your machines go in an optional, gitignored `config/devenv.local.yaml` — see [chapter 2](02-configuration-and-secrets.md). You do **not** need it for the first run below.

## Verify

```bash
scripts/verify.sh --quick
```
```text
PASS <n>/<n> <secs>s
```

One line, exit `0`. On `FAIL`, open the `target/verify/<stage>/fail.txt` it names. (Totals vary as tests are added and after earlier partial runs; see [TESTING](../TESTING.md#reading-results).)

## First run

Use the fictional fixture inventory so results are reproducible:

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"

$D hosts list
$D targets list
$D orchestrators list
$D doctor
```

Expected shape:

```text
apple-ws-01
linux-farm-01
linux-rolling-01
proxmox-01
...
doctor: degraded
  linux-farm-01: missing_tools=cvm,iacforge
```

`degraded` simply means some tools that the declared capabilities expect are not on this machine's `PATH`. It exits `0`. For machine-readable output:

```bash
$D --json doctor | jq '.data.ok'
```

Then a real operation — copy a file through the `local_fs` orchestrator and remove it:

```bash
echo hello > /tmp/devenv-demo.txt
W=$(mktemp -d)
$D --json deploy --target local.fs --artifact /tmp/devenv-demo.txt --workdir "$W" > /tmp/deploy.json
$D manage status  --handle-json "$(jq -c .data.handle /tmp/deploy.json)"
$D manage destroy --handle-json "$(jq -c .data.handle /tmp/deploy.json)"
```

![uniform surfaces](../assets/examples/uniform-surfaces.svg)

## Try it with your own host

1. Create `config/devenv.local.yaml` with one host (a host inherits OS, arch, roles and capabilities from its `host_type`):

   ```yaml
   apiVersion: devenv/v1
   kind: LabConfigLocal
   metadata: { name: my-lab }
   spec:
     hosts:
       - id: box-01
         host_type: linux_rolling_workstation
         reach: { ssh: local }      # or an alias from ~/.ssh/config
   ```
2. `uv run devenv hosts list` → `box-01`.
3. `uv run devenv provision host --host box-01 --dry-run` shows what a toolchain install would do ([chapter 5](05-provisioning.md)).

## Optional surfaces

```bash
uv sync --extra dev --extra ui             # TUI + HTTP extras
uv run devenv-tui
uv run devenv-serve                        # http://127.0.0.1:8787
uv run python -m devenv.surfaces.mcp_server
```

Details in [chapter 6](06-surfaces-cli-mcp-tui-web.md).

## Next steps

- [Configuration and secrets](02-configuration-and-secrets.md)
- [Hosts, targets, capacity](03-hosts-targets-capacity.md)
- If something fails: [Troubleshooting](07-troubleshooting-and-faq.md)
