# 5. Provisioning

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](04-deploy-and-manage.md) · [Next →](06-surfaces-cli-mcp-tui-web.md)

## Table of Contents

- [What it does (and does not)](#what-it-does-and-does-not)
- [Stacks and components](#stacks-and-components)
- [Run it](#run-it)
- [Reading the result](#reading-the-result)
- [How it reaches the host](#how-it-reaches-the-host)
- [SSH trust](#ssh-trust)
- [Errors](#errors)
- [From MCP and HTTP](#from-mcp-and-http)

## What it does (and does not)

`devenv provision host` installs a **developer toolchain stack** on a Linux host from your inventory. It is idempotent: it probes for each tool first and skips if present (unless `--force`).

| | |
|---|---|
| Built | Linux hosts: Debian/Ubuntu family (`apt`), Arch family incl. Omarchy (`pacman`), Fedora/RHEL family (`dnf`) |
| Not supported | macOS, Windows, BSD, Proxmox → `unsupported_platform` (exit `6`) |
| Not a goal | General configuration management — use Ansible/Terraform for that |

## Stacks and components

Default stack comes from `spec.provisioner.default_stack` (`rust, go, java, python`). Optional components are installed only when named.

| Component | Probe (tool on `PATH`) | Install method |
|---|---|---|
| `rust` | `rustc` | `rustup` installer |
| `go` | `go` | distro package (`golang-go`/`go`/`golang`) |
| `java` | `java` | OpenJDK 21 distro package |
| `python` | `uv` | `uv` installer, then `uv python install 3.12` |
| `c` | `gcc`, `make` | `build-essential` / `base-devel` / `gcc make` |
| `cpp` | `g++`, `cmake` | build tools + `cmake` |
| `csharp` | `dotnet` | .NET SDK package |
| `goose` | `goose` | upstream release script |

Override per run with `--stack rust,go` or per lab via `spec.provisioner.default_stack` in your local overlay.

## Run it

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"

$D provision host --host linux-farm-01 --dry-run
$D provision host --host linux-farm-01 --stack rust,go,python --dry-run
$D provision host --host linux-farm-01 --stack python --force
$D provision host --host linux-farm-01                # real install of the default stack
```

Always `--dry-run` first. A dry run still performs **read-only probes** on the host (OS detection, `which`) but installs nothing.

## Reading the result

Human output is one line per component, then `dry_run=true` for dry runs:

```text
rust: skipped
go: skipped
java: skipped
python: skipped
dry_run=true
```

With `--json`, `data.components[]` has `id`, `status`, `detail`:

| `status` | Meaning |
|---|---|
| `skipped` | Probe found the tool (detail: `already installed`) |
| `planned` | Dry run; `detail` shows the install command |
| `ok` | Installed (detail may remind you to add `$HOME/.cargo/bin` or `$HOME/.local/bin` to `PATH`) |
| `failed` | Installer exited non-zero; `detail` has the exit code and the last ~300 characters of output |

**A `failed` component does not change the process exit code** (the envelope is still `ok: true`). In scripts, check `data.components[].status`:

```bash
$D --json provision host --host linux-farm-01 --dry-run \
  | jq -e '[.data.components[].status] | index("failed") | not'
```

`data` also includes `host_id`, `os_family`, detected `distro`, the resolved `stack`, and `dry_run`.

## How it reaches the host

From the host's `reach.ssh` in your local inventory:

- `local` → commands run on the machine running `devenv`.
- anything else → `ssh -o BatchMode=yes -o ConnectTimeout=10 <target> -- <command>`; if `DEVENV_SSH_KEY_PATH` is set, `-i <key> -o IdentitiesOnly=yes` is added.

Installs use `sudo -n` (non-interactive) unless already root; if passwordless sudo is not available the component fails rather than prompting. Package-manager installs have a 30-minute timeout per step. Note that `rust`, `python` and `goose` pipe upstream installer scripts into a shell — only provision hosts where that is acceptable.

## SSH trust

If you see `error [authz]: SSH publickey denied for <target>` (exit `10`), authorize the control host's key on the target:

```bash
# on the target (console or an already trusted session)
mkdir -p ~/.ssh && chmod 700 ~/.ssh
# append the control host's id_*.pub line to ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys

# from the control host
ssh -o BatchMode=yes <user>@<alias> 'uname -a'
uv run devenv provision host --host <id> --dry-run
```

`SSH unreachable` (`dependency_fault`, exit `8`, retryable) means network/DNS/alias problems rather than keys.

## Errors

| Message | Code / exit | Fix |
|---|---|---|
| `provision.host supports linux only (host … is macos)` | `unsupported_platform` / 6 | Use a Linux host |
| `unknown provisioner component 'x'; valid: rust, go, java, python, c, cpp, csharp, goose` | `invalid_input` / 2 | Correct `--stack` |
| `unknown host id` | `unknown_host` / 3 | `devenv hosts list` |
| `unsupported Linux distro: …` | `unsupported_platform` / 6 | Distro outside apt/pacman/dnf families |
| `could not read /etc/os-release on host` | `dependency_fault` / 8 | Check shell access on the host |
| `reach.ssh is not set` | `invalid_input` / 2 | Add `reach.ssh` to the host |

## From MCP and HTTP

- MCP tool `devenv_provision_host`: `host_id` (required), `stack` (array or comma-separated string), `dry_run`, `force`.
- HTTP: `POST /api/command` with `{"name":"provision.host","args":{"host_id":"linux-farm-01","dry_run":true}}`.

Both return the same envelope as the CLI (`tests/contract/test_provision_surface.py` pins dry-run parity). Longer notes: [`user/provisioning.md`](../user/provisioning.md), [contract](../../spec/01-software-dev-environment/contracts/provisioner.md).
