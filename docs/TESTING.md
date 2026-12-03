# Testing

[← Back to Project README](../README.md) · [Docs hub](README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/)

## Table of Contents

- [The verify gate](#the-verify-gate)
- [Tiers](#tiers)
- [Contract suites](#contract-suites)
- [Running tests](#running-tests)
- [Reading results](#reading-results)
- [Skips are visible](#skips-are-visible)
- [Offline by design: what is not tested](#offline-by-design-what-is-not-tested)
- [Adding tests](#adding-tests)

## The verify gate

`scripts/verify.sh` is the single entry point. It runs one pytest invocation per test file ("stage"), records results under `target/verify/` (gitignored), and prints **exactly one line**:

```text
PASS 33/33 12s
FAIL 1/33: unit:test_x -> target/verify/<stage>/fail.txt
```

Exit codes: `0` pass, `1` fail, `2` usage / unknown stage.

![verify gate](assets/examples/verify-gate.svg)

Stages are discovered from `tests/<tier>/test_*.py` for tiers `smoke unit integration system contract perf stress torture security` (missing directories are skipped). It uses `uv run pytest` when `uv` exists, else `python3 -m pytest`.

## Tiers

| Tier | Directory | Purpose | Needs lab? |
|---|---|---|---|
| `smoke` | `tests/smoke/` | CLI imports and basic `hosts`/`targets` commands | No |
| `unit` | `tests/unit/` | Config merge and secret rejection, schemas, capacity, dispatch, doctor, envelope, drivers (local_fs), provisioner planning, TUI helpers | No |
| `integration` | `tests/integration/` | Idempotent deploy/destroy, Docker driver (dry-run always; real daemon test is skipped when no daemon), newer drivers | No (Docker optional) |
| `contract` | `tests/contract/` | Driver contracts, surface parity, HTTP surface, provision surface | No |
| `security` | `tests/security/` | Literal-secret rejection, MCP auth gate, path confinement, repo scan for secrets/hostnames | No |
| `torture` | `tests/torture/` | Failure injection: Docker down, guest SSH failure | No |
| `system` | `tests/system/` | Reference matrix digests (dry-run), BSD ready handle, k8s dry-run; live cells opt-in via `DEVENV_SYSTEM=1` | Offline dry-run always; live needs lab |
| `perf`, `stress` | *(none yet)* | Reserved names | — |

Tests use fakes (`FakeRunner`, `FakeDocker`, injected `_which`, injected provisioner `_runner`) and the fictional fixture `tests/fixtures/lab.local.yaml`, so no hypervisor, SSH host, or personal inventory is required.

## Contract suites

| Suite | File | What it pins |
|---|---|---|
| Orchestrator contract | `tests/contract/test_orchestrator_contract.py` | Every registered orchestrator satisfies the `OrchestratorDriver` contract (dry-run, idempotent destroy, missing tools reported); scaffold drivers are exempt from full lifecycle |
| Guest contract | `tests/contract/test_guest_contract.py` | Same for `GuestOSDriver` |
| Surface parity | `tests/contract/test_surface_parity.py` | Core `dispatch`, MCP `call_tool`, and CLI `--json` return the same envelope data, `ok`, `exit_code`, and `error.code` for 7 cases: `hosts.list`, `targets.list`, `targets.show` (known and unknown), `orchestrators.list`, `guests.list`, `doctor` |
| HTTP surface | `tests/contract/test_http_surface.py` | Health/tools, `POST /api/command`, GET routes, bad bodies → `invalid_input`, literal secret rejection, localhost-only CORS and Host header (skipped if `starlette`/`httpx` missing) |
| Provision surface | `tests/contract/test_provision_surface.py` | `provision.host` dry-run parity across surfaces; injected runner |
| Envelope schema | `tests/unit/test_envelope.py` | Envelopes validate against `envelope.schema.json` |

Schemas live in [`spec/01-software-dev-environment/contracts/`](../spec/01-software-dev-environment/contracts/README.md).

## Running tests

```bash
uv sync --extra dev --extra ui            # ui extra enables HTTP + TUI tests

scripts/verify.sh                         # all discovered stages
scripts/verify.sh --quick                 # smoke + unit
scripts/verify.sh --tier smoke,unit,integration,contract,security
scripts/verify.sh --only unit:test_dispatch contract:test_surface_parity
scripts/verify.sh --only security         # a whole tier directory
scripts/verify.sh --match secret          # pytest -k filter
scripts/verify.sh --failed                # re-run last failures
scripts/verify.sh --list                  # stage<TAB>tier
scripts/verify.sh --status                # re-print last line
scripts/verify.sh --report                # Markdown table (target/verify/report.md)
```

Direct pytest still works: `uv run pytest -q -rs tests/unit/test_dispatch.py`.

## Reading results

1. Run the gate. If the line starts with `PASS`, stop — do not scrape logs.
2. On `FAIL`, open `target/verify/<stage>/fail.txt` (≤ 40 lines of extracted errors). Full output is in `target/verify/<stage>/log`.
3. Fix, then `scripts/verify.sh --failed`.

Note: the printed line summarizes **all** stages recorded in `target/verify/summary.tsv`. After `--only` or `--quick`, earlier results for other stages remain in the totals until they are re-run; use a full run (no flags) for a fresh total.

## Skips are visible

Stages run `pytest -q -rs`, so every skip and its reason lands in `target/verify/<stage>/log`. Skips are **not** passes. Expected skips today come from the scaffold-driver exemptions in the contract suites (e.g. "scaffold: full lifecycle not required"), optional dependencies/daemons (Docker daemon, `starlette`/`httpx`), and system-tier live paths that require `DEVENV_SYSTEM=1` / lab tools.

```bash
uv run pytest tests -q -rs | tail -12
```

## Offline by design: what is not tested

- No live VM, Kubernetes, Proxmox, Parallels, or Tart execution — drivers are exercised with injected runners.
- No real remote SSH provisioning in CI; the SSH runner is covered through fakes and failure-mapping tests.
- Live system cells (real BSD boot, live cluster) are opt-in (`DEVENV_SYSTEM=1`); offline dry-run paths always run under `tests/system/`.
- The TUI has unit smoke tests only (interactive I/O).

See [EVIDENCE](EVIDENCE.md) for how these limits affect what the docs may claim.

## Adding tests

1. Put the file in the right tier directory (`test_*.py`); `verify.sh` discovers it automatically.
2. Use `tests/fixtures/lab.local.yaml` or `tmp_path` — never real hostnames, keys, or tokens (the security tier scans for them).
3. New driver → add it to the registry; the contract suites pick it up automatically.
4. New surface command → add a parity case in `tests/contract/test_surface_parity.py`.
