# Evidence

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

How to check the claims in these docs yourself, and what each kind of evidence does **not** prove.

## Table of Contents

- [Rules for claims](#rules-for-claims)
- [The PASS line](#the-pass-line)
- [Claim → evidence map](#claim--evidence-map)
- [Surface parity](#surface-parity)
- [Maturity labels](#maturity-labels)
- [What is not evidenced](#what-is-not-evidenced)
- [Reproduce everything](#reproduce-everything)

## Rules for claims

1. A claim in docs must be reproducible with a command in this repo (CLI, `verify.sh`, or a named test).
2. "Built" means implemented **and** covered by an offline test. "Beta" means a driver exists and passes the contract suite with an injected runner, but has not been shown against a live lab in CI. "Scaffold" means state-only or partial. "Planned" means not in the tree.
3. Skipped tests are not passes; skips are reported in stage logs (see [TESTING](TESTING.md#skips-are-visible)).
4. Counts (drivers, targets, tests) are re-derived from the registries/config, not hand-maintained — re-check them when they change.

## The PASS line

```bash
scripts/verify.sh
```
```text
PASS <passed>/<total> <secs>s
```

Format and meaning:

| Output | Meaning | Exit |
|---|---|---|
| `PASS n/n Ns` | Every recorded stage (one stage = one test file) passed | 0 |
| `FAIL k/n: <stage> ... -> target/verify/<stage>/fail.txt` | `k` stages failed; first ≤40 error lines are in `fail.txt` | 1 |
| `no stages matched (try --list)` / `unknown stage` | Usage error | 2 |

What a `PASS` proves: every stage's pytest run exited 0 on this machine at that time. What it does not prove: anything outside the offline tiers (live VMs, remote SSH, real clusters) — see [below](#what-is-not-evidenced).

`target/verify/summary.tsv` has one row per stage (`stage  tier  PASS|FAIL  seconds`); `scripts/verify.sh --report` renders it as a Markdown table. The repo's [as-built ledger](../spec/01-software-dev-environment/as-built.md) records earlier gate results (e.g. `PASS 25/25 3s`) with their dates; the stage count grows as tests are added, so do not compare totals across dates.

![verify gate](assets/examples/verify-gate.svg)

## Claim → evidence map

| Claim in docs | Evidence |
|---|---|
| 12 dispatch commands, 12 MCP tools | `devenv.core.dispatch.COMMANDS`; `tools/list` over stdio; `tests/security/test_mcp_authz.py::test_registry_shape` |
| 10 orchestrators / 7 guests | `devenv orchestrators list`, `devenv guests list`; `tests/unit/test_registry.py`, `tests/unit/test_guest_registry.py` |
| Maturity per driver | `maturity` field in `--json` output of the two list commands |
| 14 seed targets | `devenv targets list` (14 rows) |
| Config merge, local overlay wins | `tests/unit/test_config_merge.py` |
| Literal secrets rejected in config | `tests/unit/test_config_secrets.py` |
| Literal `token`/`password` rejected at dispatch | `tests/security/test_mcp_authz.py`, `tests/contract/test_http_surface.py::test_literal_secret_rejected` |
| No secrets / personal hostnames committed | `tests/security/test_no_secrets_in_repo.py` |
| `local_fs` path confinement | `tests/security/test_path_confine.py` |
| Idempotent destroy | `tests/unit/test_destroy_idempotent.py`, `tests/integration/test_deploy_idempotent.py` |
| Error code → exit code table | `src/devenv/core/errors.py` (`EXIT_CODES`); `tests/unit/test_envelope.py` |
| Capacity smallest-fit placement | `tests/unit/test_capacity.py` |
| Provisioning plans per distro family | `tests/unit/test_provision_linux.py`, `test_provision_stack.py` |
| HTTP is loopback-only | `tests/contract/test_http_surface.py` (Host header, CORS) |

## Surface parity

The headline "one command, same answer everywhere" claim is backed by `tests/contract/test_surface_parity.py`. For each case it calls core `dispatch`, MCP `call_tool`, and CLI `--json` (through Typer's `CliRunner`) against the fictional fixture inventory and asserts:

- all three envelopes validate against `envelope.schema.json`;
- `ok` and `exit_code` are identical, and the CLI process exit code equals `envelope.exit_code`;
- `data` is identical after removing `started_at` / `finished_at`;
- on failure, `error.code` is identical.

Covered cases (7): `hosts.list`, `targets.list`, `targets.show` for a known id, `orchestrators.list`, `guests.list`, `doctor`, and `targets.show` for an unknown id. Provisioning has its own dry-run parity in `tests/contract/test_provision_surface.py`; HTTP parity is in `tests/contract/test_http_surface.py`.

**Gaps:** `deploy` and `manage *` are not in the parity table (they are covered by dispatch/integration tests); the TUI and web UI are not parity-tested; MCP is exercised in-process and via one stdio round-trip test.

Do it by hand:

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"
$D --json targets list | jq 'del(.started_at,.finished_at)' > /tmp/cli.json
echo '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"devenv_targets_list","arguments":{}}}' \
  | uv run python -m devenv.surfaces.mcp_server | jq '.result.structuredContent | del(.started_at,.finished_at)' > /tmp/mcp.json
# Note: the stdio server reads config/devenv.local.yaml, so use matching inventories when diffing `hosts`/`doctor`.
diff /tmp/cli.json /tmp/mcp.json && echo same
```

(`targets list` comes from the committed config, so it matches regardless of local inventory.)

## Maturity labels

Labels are properties of the code, not of the docs:

```bash
uv run devenv --local tests/fixtures/lab.local.yaml --json orchestrators list \
  | jq -r '.data.orchestrators[] | "\(.name)\t\(.maturity)"'
```

Snapshot at time of writing — orchestrators: `local_fs` stable; `docker kubernetes libvirt parallels qemu_bsd tart cvm iacforge` beta; `proxmox` scaffold. Guests: `linux_libvirt windows_libvirt windows_parallels` stable; `freebsd_qemu macos_tart` beta; `openbsd_qemu linux_proxmox` scaffold. If the command disagrees with this text, the command is right and the doc is stale.

## What is not evidenced

| Not covered | Consequence for docs |
|---|---|
| Live hypervisor / VM / Kubernetes / Proxmox runs | Beta and scaffold drivers must not be described as production-ready |
| Remote `hosts probe` | Docs state probes check the invoking machine's `PATH` only |
| Live SSH provisioning in CI | `provision host` is "built, fake-tested"; run `--dry-run` first on your hosts |
| Remote Nexus/OCI registry | Documented as **Planned**, never as available |
| `mgtls` trust | **Built** — `trust doctor|sign|verify`; see [user/trust](user/trust.md) |
| Live system matrix | **Built** — `tests/system/` TC-23–25; live cells require `DEVENV_SYSTEM=1` |
| Local bootstrap | **Built** — example + checklist; real `devenv.local.yaml` uncommitted |
| As-built (Tasks 0–14) | **Built** — [as-built](../spec/01-software-dev-environment/as-built.md) |
| Local FS artifact registry | **Built** — `target/devenv/registry/`; [user/registry](user/registry.md); [ADR 0002](../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md) |
| Pipeline runner | **Built** — unit + integration tests; verify **PASS** gate (TC-06) |
| Security beyond the listed tests | Threat model in [purpose.md](purpose.md#threat-model) lists residual risk |

## Reproduce everything

```bash
uv sync --extra dev --extra ui
scripts/verify.sh                          # one line
scripts/verify.sh --report                 # per-stage table
uv run pytest tests -q -rs | tail -20      # totals and skip reasons
```
