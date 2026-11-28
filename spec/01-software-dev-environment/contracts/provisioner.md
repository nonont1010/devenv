# Contract: Host stack provisioner

Set up a remote (or local) node so it can participate in the devenv software
development environment. Thin adapter over an injected SSH/`Runner`; does not
reimplement language toolchains beyond calling their official installers.

## Goal

Idempotently install a **dev stack** on a host from inventory (`Host.id`),
selected via config, CLI flags, or MCP args.

## Default stack

| Component id | Meaning | Default |
|---|---|---|
| `rust` | rustup stable + cargo | **yes** |
| `go` | Go toolchain | **yes** |
| `java` | JDK (Temurin/OpenJDK) | **yes** |
| `python` | uv + CPython | **yes** |
| `c` | C toolchain (gcc/clang + make) | opt-in |
| `cpp` | C++ toolchain (+ cmake) | opt-in |
| `csharp` | .NET SDK | opt-in |
| `goose` | Block Goose CLI | opt-in |

Unknown component ids → `invalid_input`.

## Config (`config/devenv.yaml`)

```yaml
spec:
  provisioner:
    default_stack: [rust, go, java, python]
    # optional_components listed for discovery; not installed unless selected
    optional_components: [c, cpp, csharp, goose]
```

Local overrides may set `spec.provisioner.default_stack` in
`config/devenv.local.yaml` (still no secrets).

## Core command

```
provision.host  args: {
  host_id: str,                 # required inventory id
  stack?: list[str],            # default = config provisioner.default_stack
  dry_run?: bool,               # plan only; no remote mutation
  force?: bool                  # re-run installers even if probe says present
}
```

Envelope `command`: `provision host`.

### Success `data`

```json
{
  "host_id": "linux-rolling-01",
  "os_family": "linux",
  "distro": "arch",
  "stack": ["rust", "go", "java", "python"],
  "dry_run": false,
  "components": [
    {"id": "rust", "status": "ok"|"planned"|"skipped"|"failed", "detail": "..."}
  ]
}
```

### Errors

| Condition | `error.code` |
|---|---|
| Unknown host | `unknown_host` |
| Unknown component | `invalid_input` |
| SSH unreachable / pubkey denied | `authz` (retryable) or `dependency_fault` |
| Unsupported os_family for a component | `unsupported_platform` |
| Installer failure mid-run | `partial_state` (completed components listed) |

## Surfaces (uniform)

| Surface | Form |
|---|---|
| Config | `spec.provisioner.default_stack` |
| Core | `dispatch(Command("provision.host", …))` |
| CLI | `devenv provision host --host ID [--stack rust,go,…] [--dry-run] [--force]` |
| MCP | `devenv_provision_host` |
| HTTP | `POST /api/command` with name `provision.host` / `devenv_provision_host` |
| TUI/Web | later: action on Hosts row (not required for Task 1b) |

## Runner seam

Mutating steps go through an injectable callable
`run_remote(host, argv, *, env=None) -> ExecResult` (SSH when
`reach.ssh != "local"`, else local subprocess). Unit/contract tests inject a
fake; never hard-code personal hostnames in committed tests (use fixtures).

## Linux install strategy (v1)

Detect package family: `apt` | `pacman` | `dnf` (Omarchy → pacman).

| Component | Approach |
|---|---|
| rust | `curl https://sh.rustup.rs \| sh -s -- -y` if `rustc` missing |
| go | official tarball under `~/sdk/go` or distro package; prefer mise if present |
| java | Temurin 21 via distro or Adoptium script |
| python | install `uv`, then `uv python install 3.12` |
| c / cpp | distro build-essential / base-devel + cmake |
| csharp | Microsoft package repo + `dotnet-sdk` (or pacman `dotnet-sdk`) |
| goose | official install script (env-injected `GITHUB_TOKEN` only if required) |

Idempotent: probe `which`/`--version` before install unless `force`.

## Security

- No secrets in git or in generated remote scripts checked into the repo.
- SSH key path from `DEVENV_SSH_KEY_PATH` / agent only.
- Scripts run non-interactively; no password prompts.
