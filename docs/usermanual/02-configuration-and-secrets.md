# 2. Configuration and Secrets

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](01-getting-started.md) · [Next →](03-hosts-targets-capacity.md)

## Table of Contents

- [Two files, one merged view](#two-files-one-merged-view)
- [The committed baseline](#the-committed-baseline)
- [The local overlay](#the-local-overlay)
- [Merge rules](#merge-rules)
- [Secrets by name](#secrets-by-name)
- [Environment variables](#environment-variables)
- [What gets rejected](#what-gets-rejected)
- [Pointing at other files](#pointing-at-other-files)
- [Reference](#reference)

## Two files, one merged view

| File | In git? | Holds |
|---|---|---|
| `config/devenv.yaml` | yes | Abstract `host_types`, 14 `targets`, `capacity`, `task_profiles`, `secret_refs` (names), `provisioner`, `tooling`, `policy` |
| `config/devenv.local.yaml` | **no** | Concrete `hosts`, SSH `reach`, hardware size, tooling paths |

The loader reads the baseline, then deep-merges the local file over it. If the local file is missing, commands still run and every envelope carries a warning: `local inventory not found (...); no concrete hosts`.

## The committed baseline

Top-level keys under `spec:` in [`config/devenv.yaml`](../../config/devenv.yaml):

| Key | Purpose |
|---|---|
| `secret_refs` | Logical secret → env var *name* (`env:`) or path env var (`path_env:`) |
| `host_types` | `apple_silicon_workstation`, `linux_x86_vm_farm`, `linux_rolling_workstation`, `proxmox_control_plane` with default OS, arch, roles, capabilities, `default_capacity_pool` |
| `targets` | 14 seed targets with `orchestrator`, optional `guest_driver`, `preferred_host_types`, `default_task_profile` |
| `capacity`, `task_profiles` | Capacity classes and task → class map ([chapter 3](03-hosts-targets-capacity.md#capacity-classes)) |
| `provisioner` | `default_stack: [rust, go, java, python]`, `optional_components: [c, cpp, csharp, goose]` |
| `tooling` | Logical sibling tools → `path_env` variable names |
| `policy` | `secrets_in_repo: forbid`, `inject_secrets: environment_only`, … |

## The local overlay

A host only needs an `id`, a `host_type`, and how to reach it; OS family, arch, roles, capabilities and capacity pool are inherited from the host type.

```yaml
apiVersion: devenv/v1
kind: LabConfigLocal
metadata: { name: my-lab }
spec:
  hosts:
    - id: box-01                      # ^[a-z][a-z0-9-]{0,31}$
      host_type: linux_rolling_workstation
      reach:
        ssh: local                    # "local" or an SSH alias from ~/.ssh/config
      ram_gib: 32                     # optional, used by capacity placement
      cpu_threads: 16
```

Optional per-host fields: `display_name`, `os_name`, `ram_gib`, `cpu_threads`, `capacity_pool`, `labels`, and overrides for `os_family`, `arch`, `roles`, `capabilities`. Records are validated against [`host.schema.json`](../../spec/01-software-dev-environment/contracts/host.schema.json). Unknown `host_type` → `invalid_input`; duplicate ids → `invalid_input`.

See a working sample (fictional, `.invalid` hosts): [`tests/fixtures/lab.local.yaml`](../../tests/fixtures/lab.local.yaml).

## Merge rules

- Mappings merge recursively.
- Lists of `{id: ...}` items merge **by id** (a local target or host with an existing id patches that entry).
- Anything else (scalars, plain lists) is replaced by the local value.

This lets you override, say, `spec.capacity.large.cloud.aws` or one target's `preferred_host_types` without copying the whole file.

## Secrets by name

`devenv` never stores or accepts secret values in config, flags, or logs.

```yaml
secret_refs:
  registry_token:
    env: DEVENV_REGISTRY_TOKEN       # value read from the process environment
  kubeconfig_path:
    path_env: DEVENV_KUBECONFIG      # env var holds a file path
```

Set values in your shell or `.env` (gitignored):

```bash
cp .env.example .env
$EDITOR .env                          # fill in locally; never commit
set -a; . ./.env; set +a              # export for this shell
```

Resolution is the environment first, then the OS keychain for refs that set `keychain: true`; `github_token` also accepts `GH_TOKEN`. An unset ref raises `authz` ("set environment variable …"). Vault brokers described in older design pages are **not implemented**.

### OS keychain

```yaml
spec:
  secret_refs:
    registry_token:
      env: DEVENV_REGISTRY_TOKEN
      keychain: true      # used only when DEVENV_REGISTRY_TOKEN is unset
```

Store the value yourself, with service `devenv` and the ref name as the account:

```bash
secret-tool store --label devenv service devenv account registry_token   # Linux
security add-generic-password -s devenv -a registry_token -w              # macOS
```

`registry publish|pull` and `trust sign|verify|doctor` use it (add `keychain: true` to `signing_identity` for signing). `devenv` only reads the item. Network callers of `devenv-lan` never reach the keychain. A locked keychain may show an OS unlock prompt; after 30 seconds the lookup is treated as unavailable.

Where secrets are consumed today: the `kubernetes` driver reads the kubeconfig path from `DEVENV_KUBECONFIG`; `provision host` passes `DEVENV_SSH_KEY_PATH` to `ssh -i` when set. Other refs are declared for future pipeline stages.

## Environment variables

| Variable | Role |
|---|---|
| `GITHUB_TOKEN` / `GH_TOKEN`, `DEVENV_REGISTRY_TOKEN` | Declared secret refs |
| `DEVENV_SIGNING_IDENTITY` | Required for `trust sign` / `trust verify` ([trust](../user/trust.md)) |
| `DEVENV_SSH_KEY_PATH` | SSH identity for remote `provision host` |
| `DEVENV_KUBECONFIG` | Kubeconfig path for the `kubernetes` driver |
| `DEVENV_CVM_ROOT`, `DEVENV_IACFORGE_ROOT` | `cvm` / `iacforge` checkouts or binaries |
| `DEVENV_LIN_DEVVM_ROOT`, `DEVENV_WIN_DEVVM_ROOT` | `lin-devvm` / `win-devvm` script roots |
| `DEVENV_GHA_VM_RUNNERS_ROOT`, `DEVENV_BUILD_TOOLING_ROOT` | Declared tooling roots (unused so far) |
| `DEVENV_MGTLS_ROOT` | `mgtls` binary/checkout for trust surfaces |
| `DEVENV_CONTRACTS_DIR` | Override schema directory |
| `DEVENV_MCP_REQUIRE_AUTH`, `DEVENV_MCP_TOKEN` | MCP auth gate ([chapter 6](06-surfaces-cli-mcp-tui-web.md#mcp)) |

## What gets rejected

Both YAML files are scanned on load. These produce `invalid_input` (exit `2`) naming the path, never the value:

```yaml
spec:
  hosts:
    - id: box-01
      host_type: linux_rolling_workstation
      token: abc123                  # key looks secret and value is not an env-var name
```
```text
error [invalid_input]: bad.local.yaml: literal secret material is forbidden at spec.hosts[0].token; use secret_refs with env:/path_env: instead
```

Also rejected: PEM private-key blocks, AWS access key ids, GitHub token shapes, and `secret_refs` entries that are plain strings or whose `env`/`path_env` is not an `UPPER_SNAKE` name. Keys ending in `_env` with an env-var-name value are fine (`token_env: MY_VAR`).

At dispatch time, literal `token`/`password` **arguments** (MCP/HTTP/JSON) are refused with an `authz` envelope — pass the variable *name* instead.

## Pointing at other files

```bash
uv run devenv --local ~/labs/home.yaml hosts list      # different overlay
uv run devenv --root /path/to/checkout hosts list      # root must contain config/devenv.yaml
```

`devenv-serve` and `devenv-tui` accept the same `--root` / `--local` flags.

## Reference

- [running.md → environment variables](../running.md#environment-variables)
- [`docs/user/configuration.md`](../user/configuration.md) — longer walkthrough (some sections describe planned pipeline/keychain features)
- [`contracts/secrets.md`](../../spec/01-software-dev-environment/contracts/secrets.md)
