# 7. Troubleshooting and FAQ

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](06-surfaces-cli-mcp-tui-web.md)

## Table of Contents

- [First steps](#first-steps)
- [Errors by code](#errors-by-code)
- [Symptoms](#symptoms)
- [Verify gate failures](#verify-gate-failures)
- [FAQ](#faq)

## First steps

1. Reproduce with `--json` and read `error.code`, `error.message`, `error.path`, and `warnings`.
2. Check the exit code (`echo $?`): see the table below or [running.md](../running.md#exit-codes).
3. Run `devenv doctor --json` for missing tools.
4. Try the fictional fixture to separate your config from the tool: `uv run devenv --local tests/fixtures/lab.local.yaml hosts list`.

## Errors by code

| Exit | Code | Typical message | Cause and fix |
|---|---|---|---|
| 2 | `invalid_input` | `missing committed config: …/config/devenv.yaml` | `--root` points at a directory without `config/devenv.yaml` |
| 2 | `invalid_input` | `…: literal secret material is forbidden at spec…` | A YAML key/value looks like a secret. Move it to an env var and reference it via `secret_refs` ([ch. 2](02-configuration-and-secrets.md#what-gets-rejected)) |
| 2 | `invalid_input` | `hosts[0]: host_type 'x' not defined in host_types` | Typo in `host_type`; use one of the four baseline types or define yours in the committed config |
| 2 | `invalid_input` | `duplicate host id` | Two hosts share an `id` |
| 2 | `invalid_input` | `unknown provisioner component 'x'` | Use `rust, go, java, python, c, cpp, csharp, goose` |
| 2 | usage error (Typer box) | `hosts probe requires --host ID or --all`; `No such option: --token` | Fix the flags; secrets are never accepted as flags |
| 3 | `unknown_host` | `unknown host id: x` | Not in the merged inventory; `devenv hosts list` |
| 4 | `unknown_target` | `unknown target id: x` | `devenv targets list` |
| 5 | `unknown_orchestrator` | `unknown orchestrator: 'x'` | `devenv orchestrators list` |
| 6 | `unsupported_platform` | `provision.host supports linux only` | Host is not Linux |
| 6 | `unsupported_platform` | `orchestrator 'parallels' runs on darwin only; this machine is linux` | Run it on a machine whose OS the driver supports (`orchestrators list --json` shows `platforms`) |
| 7 | `missing_tool` | driver reports a required executable absent | Install it or set the relevant `DEVENV_*_ROOT` |
| 8 | `dependency_fault` | `orchestrator 'cvm' is not yet supported via dispatch; available: docker, kubernetes, libvirt, local_fs, parallels, proxmox, qemu_bsd, tart` | Known limitation — see [ch. 4](04-deploy-and-manage.md#what-works-today) |
| 8 | `dependency_fault` | `SSH unreachable: <target>` | Network, alias, or `reach.ssh` problem (retryable) |
| 9 | `timeout` | substrate call exceeded its limit | Retry; check host load |
| 10 | `authz` | `literal token values are not accepted; use token_env …` | Pass an env var *name* |
| 10 | `authz` | `SSH publickey denied for <target>` | [Authorize the key](05-provisioning.md#ssh-trust) |
| 10 | `authz` | `secret_ref x unavailable: set environment variable NAME` | Export `NAME` |
| 10 | `authz` | `authentication required` / `authentication failed` | MCP auth gate: set `auth_token_env` to a variable equal to `DEVENV_MCP_TOKEN` |
| 11 | `partial_state` | operation partially applied | Inspect the workdir/handle state; `manage destroy` (optionally `--force`) is idempotent |
| 70 | `internal` | `internal error: <Type>` | A bug; run with `--json`, report with the command (no secrets) |

## Symptoms

**`warnings: ["local inventory not found …"]` and `hosts list` prints nothing.** No `config/devenv.local.yaml`. Create it ([ch. 1](01-getting-started.md#try-it-with-your-own-host)) or pass `--local FILE`.

**`doctor: degraded` but exit code is 0.** By design. Branch on `data.ok`.

**`hosts probe` says tools are present on a remote host that doesn't have them (or vice versa).** Probes use `PATH` on the machine running `devenv`; remote probing is not built. The envelope warns about this for non-local hosts.

**`deploy` printed a handle but I can't find the files.** The default workdir is a new temp directory per call. Use `--workdir DIR`, and keep the JSON handle (`.data.handle`, `.data.endpoints.path`) for `manage`.

**`manage status` after `destroy` returns success with `phase=stopped`.** Expected: destroy is idempotent and status reports a stopped/absent deployment rather than an error.

**`provision host` exits 0 but a tool is missing afterwards.** A component can report `failed` without changing the exit code, or install into a directory not on `PATH` (`$HOME/.cargo/bin`, `$HOME/.local/bin`). Read `data.components[]`.

**`provision host` hangs or fails on sudo.** Installs use `sudo -n`; passwordless sudo (or root) is required.

**`devenv-serve` says it requires the http extra.** `uv sync --extra http` (exit `2`).

**`devenv-tui` says textual is not installed.** `uv sync --extra tui` (exit `2`).

**Browser shows "The web UI is not built".** `cd web && npm install && npm run build`, restart `devenv-serve`.

**HTTP 400 `Content-Type must be application/json`.** Add `-H 'content-type: application/json'`.

**HTTP request rejected with 400 and "Invalid host header".** Only loopback hosts are accepted; use `127.0.0.1` / `localhost`.

**MCP client shows tools but every call returns `authz`.** `DEVENV_MCP_REQUIRE_AUTH=1` is set on the server; add `auth_token_env` to calls, and make sure `DEVENV_MCP_TOKEN` is set on the server.

**`uv: command not found`.** Use a venv with `pip install -e '.[dev]'` and run `devenv …` directly; `scripts/verify.sh` falls back to `python3 -m pytest`.

## Verify gate failures

```bash
scripts/verify.sh
# FAIL 1/33: unit:test_x -> target/verify/<stage>/fail.txt
cat target/verify/unit_test_x/fail.txt        # directory name uses '_' instead of ':'
scripts/verify.sh --failed                    # re-run only failures
```

- A stage that needs `starlette`/`httpx` skips without the `http` extra; install `--extra ui` for full coverage.
- The one-line total includes previous results from `target/verify/summary.tsv`; run `scripts/verify.sh` with no flags for a clean total.
- `unit:test_docs_pages_links` checks that `docs/index.html` only links to files that exist; fix the link or add the missing page.
- `security:test_no_secrets_in_repo` fails if a secret-like string or a personal hostname shows up in tracked files; replace with a fixture id or an env-var name.

More: [TESTING](../TESTING.md).

## FAQ

**Is this a replacement for Ansible, Terraform, or iacforge?**
No. `devenv` is a placement and uniform-surface layer. It can call `iacforge` through a (beta) driver, and `provision host` installs only a small dev toolchain. See [Purpose](../purpose.md#what-devenv-is-not).

**Can I run `devenv build`, `devenv test`, or a pipeline?**
`devenv pipeline run|status` is available (verify-gated stages — [pipelines](../user/pipelines.md)). Local FS `registry publish|pull` is built ([registry](../user/registry.md)); remote Nexus/OCI and standalone `build`/`test` are still planned.

**Why can I only deploy through `local_fs`, `docker`, `libvirt`, `kubernetes`, `parallels`, `qemu_bsd`, `tart`, and `proxmox`?**
`dispatch` currently wires `deploy`/`manage` to those eight drivers (`docker` only against the local daemon, `libvirt` only on the local host, `kubernetes` through the local `kubectl`, `parallels` only on the local macOS host, `qemu_bsd` only on the local host, `tart` only on the local macOS host, `proxmox` only on a local Linux host, where it records state and creates no VM). The other two drivers implement the contract and are tested with fakes, but are not routed yet.

**What do stable / beta / scaffold mean?**
Driver maturity as reported by `devenv orchestrators list --json`. Stable and beta both mean "passes the offline contract suite"; scaffold means state-only or partial. None are proven against a live lab by CI. See [EVIDENCE](../EVIDENCE.md#maturity-labels).

**Where do my hostnames go?**
Only in `config/devenv.local.yaml` (gitignored) or a file you pass with `--local`. Committed files use abstract `host_type`s; docs use fictional ids.

**Where do secrets go?**
In environment variables (or a gitignored `.env`). Config stores the variable *names*. Literal secrets in YAML or arguments are rejected.

**Does `devenv` need cloud accounts?**
No. Cloud SKUs in the capacity catalog are sizing guidance; nothing calls a cloud API.

**Is the HTTP API safe to expose?**
No. It has no authentication and is designed for loopback only.

**How do I add an orchestrator or guest driver?**
Implement the contract in a new module with a `DRIVER` (and `EXAMPLES`), add one line to the registry; the contract suites auto-discover it. See [Architecture](../architecture.md#orchestrator-and-guest-drivers) and [`contracts/orchestrator.md`](../../spec/01-software-dev-environment/contracts/orchestrator.md).

**How do I know the docs are right?**
Commands are exercised against the fixture inventory, counts come from the registries, and `scripts/verify.sh` gates the code. See [EVIDENCE](../EVIDENCE.md).
