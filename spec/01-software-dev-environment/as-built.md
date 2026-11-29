# As-built (milestone: plan amend + Tasks 0–8)

Date: 2026-11-28

## Delivered

| Item | Location |
|---|---|
| Generic lab config | `config/devenv.yaml` |
| Local inventory (uncommitted) | `config/devenv.local.yaml` (gitignored) |
| Secrets contract | `contracts/secrets.md`, `.env.example`, `.gitignore` |
| Capacity + cloud SKUs | `contracts/capacity.md`, capacity section in config |
| Architecture + user docs | `docs/architecture/*`, `docs/user/*` (25 mermaid diagrams) |
| Package + verify gate | `pyproject.toml`, `scripts/verify.sh` |
| Core: config/hosts/targets/capacity/doctor | `src/devenv/core/` |
| Orchestrators (10) | `src/devenv/orchestrators/` |
| GuestOS drivers (7) | `src/devenv/guests/` |

## Verification evidence

```
scripts/verify.sh --tier smoke,unit,integration,contract,security
PASS 25/25 3s
```

## Deviations

- Orchestrator/Guest maturity attribute named `maturity` (not `status`) to avoid clashing with `status()` method.
- Driver domain types live in `orchestrators/types.py` and `guests/types.py` until unified (Task 8).
- Schemas loaded from `spec/.../contracts` via path / `DEVENV_CONTRACTS_DIR`.
- Contract doctor probes a platform from `driver.platforms` (not hard-coded linux).

## Task 9 — Pipeline runner

- `src/devenv/pipeline/` — load PipelineSpec, run stages, persist state under `target/devenv/pipelines/<name>/`.
- `verify_script` / `verify:` stages require `scripts/verify.sh` **PASS** line (TC-06; skipped ≠ passed).
- Surfaces: `devenv pipeline run|status`, MCP `devenv_pipeline_run|status`, dispatch `pipeline.run|status`.
- Example: `pipelines/devenv-self.yaml`.
- Boundary: [ADR 0001 — iacforge](adr/0001-iacforge-boundary.md).

## Not yet built

Tasks 10–14 (artifact registry, trust/mgtls, live system matrix, bootstrap checklist polish).

## Task 1b — Host stack provisioner

| Item | Location |
|---|---|
| Core provisioner | `src/devenv/provision/` (`provision_host`, `resolve_stack`, Linux recipes) |
| Dispatch | `provision.host` in `src/devenv/core/dispatch.py` |
| CLI | `devenv provision host` in `src/devenv/surfaces/cli.py` |
| MCP / HTTP | `devenv_provision_host` in `mcp_server.py` (HTTP via `/api/command` mapping) |
| Contract tests | `tests/contract/test_provision_surface.py` (dry-run parity + `_runner` inject) |
| User doc | `docs/user/provisioning.md` |

Default stack from `spec.provisioner.default_stack` in `config/devenv.yaml`.

## Task 8 — Uniform surfaces (CLI + MCP + parity)

| Item | Location |
|---|---|
| Core dispatch | `src/devenv/core/dispatch.py` (`Command`, `dispatch`, `COMMANDS`) |
| CLI (Typer, `--json`) | `src/devenv/surfaces/cli.py` |
| MCP adapter | `src/devenv/surfaces/mcp_server.py` (`call_tool`) |
| Surface parity (TC-22) | `tests/contract/test_surface_parity.py` |

Parity cases (7): `hosts.list`, `targets.list`, `targets.show` (`linux.amd64.docker`), `orchestrators.list`, `guests.list`, `doctor`, unknown `targets.show` (`error.code` = `unknown_target`).

Verify: `scripts/verify.sh --tier smoke,unit,integration,contract,security` → `PASS 25/25 3s`.

## Task 8b — UI surfaces (TUI + HTTP/Web)

| Item | Location |
|---|---|
| TUI (Textual) | `src/devenv/surfaces/tui.py` — entry `devenv-tui` |
| HTTP API | `src/devenv/surfaces/http_api.py` — entry `devenv-serve` (`127.0.0.1` only) |
| Web UI | `web/` — Vite/React/TS, shadcn/ui, lumagrid |
| HTTP contract tests | `tests/contract/test_http_surface.py` |
| TUI tests | unit/smoke only (no full parity — interactive) |

Substrate: Textual for TUI (not ratatui/Rich-alone). Web per uniform-surface decision above.

## Task 6 — GuestOS drivers delivered

| Driver | Module |
|---|---|
| `linux_libvirt` | `src/devenv/guests/linux_libvirt.py` |
| `windows_libvirt` | `src/devenv/guests/windows_libvirt.py` |
| `windows_parallels` | `src/devenv/guests/windows_parallels.py` |
| `freebsd_qemu` | `src/devenv/guests/freebsd_qemu.py` |
| `openbsd_qemu` | `src/devenv/guests/openbsd_qemu.py` |
| `macos_tart` | `src/devenv/guests/macos_tart.py` |
| `linux_proxmox` | `src/devenv/guests/linux_proxmox.py` |

Shared: `guests/types.py` (contract types), `guests/registry.py` (`GUEST_MODULES`, `list_drivers`, `get_driver`, `get_module`).

Tests (all offline, FakeRunner only):

- `tests/unit/test_guest_registry.py` — 7 names, `UnknownDriverError`, every module imports
- `tests/unit/test_guest_linux.py` — TC-05: provision/wait/ssh/destroy argv + env, name validation
- `tests/contract/test_guest_contract.py` — TC-21: exports + lifecycle for every driver via `make_test_driver()`; scaffold drivers only check attributes and that `provision` raises `DependencyFault`
- `tests/torture/test_guest_ssh_fail.py` — TC-18: typed errors on ssh/backing-tool failure

Verify: `scripts/verify.sh --tier unit,contract` (add `torture` for TC-18).

Deviations:

- Guest maturity attribute is `maturity` (same as orchestrators), not `status`.
- Contract lifecycle asserts `status().phase in PHASES` (not strictly `ready`) because default `make_test_driver()` fakes may return generic output; linux readiness is asserted precisely in the unit test.

## Task 7 — Remaining orchestrators (wired)

| Driver | Module |
|---|---|
| `libvirt` | `src/devenv/orchestrators/libvirt.py` |
| `parallels` | `src/devenv/orchestrators/parallels.py` |
| `qemu_bsd` | `src/devenv/orchestrators/qemu_bsd.py` |
| `tart` | `src/devenv/orchestrators/tart.py` |
| `kubernetes` | `src/devenv/orchestrators/kubernetes.py` |
| `proxmox` | `src/devenv/orchestrators/proxmox.py` |
| `cvm` | `src/devenv/orchestrators/cvm.py` |
| `iacforge` | `src/devenv/orchestrators/iacforge.py` |

Registry: `ORCHESTRATOR_MODULES` now lists 10 drivers (`local_fs`, `docker` + the 8 above).

Tests:

- `tests/unit/test_registry.py` — exact 10-name set; `get_driver` parametrized over all; unknown-driver error still lists `local_fs`
- `tests/contract/test_orchestrator_contract.py` — scaffold drivers skip full lifecycle; `test_scaffold_deploy_dry_or_raises`; unknown config keys rejected for all drivers
- `tests/integration/test_orch_new_drivers.py` — registered names + importable (skips if a module is absent)

Verify: `scripts/verify.sh --tier unit,contract,integration` (full gate: `smoke,unit,integration,contract,security` → `PASS 22/22 4s`).
