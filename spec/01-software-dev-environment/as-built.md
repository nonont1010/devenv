# As-built — devenv control plane (Tasks 0–14)

Date: 2026-11-29  
Milestone: contract-first plan through local bootstrap + as-built closeout.

## Verification evidence

```
scripts/verify.sh --tier smoke,unit,integration,contract,security,system
PASS 46/46
```

## Delivered summary

| Area | Location / notes |
|---|---|
| Generic lab config | `config/devenv.yaml` |
| Local inventory template | `config/devenv.local.yaml.example` (real `devenv.local.yaml` gitignored) |
| Secrets contract | `contracts/secrets.md`, `.env.example`, `.gitignore` |
| Capacity + cloud SKUs | `contracts/capacity.md`, capacity section in config |
| Architecture + user docs | `docs/architecture/*`, `docs/user/*` |
| Package + verify gate | `pyproject.toml`, `scripts/verify.sh` |
| Core | `src/devenv/core/` (config, hosts, targets, capacity, doctor, dispatch, envelope) |
| Orchestrators (10) | `src/devenv/orchestrators/` |
| GuestOS drivers (7) | `src/devenv/guests/` |
| Surfaces | CLI, MCP, TUI, HTTP/Web |
| Provisioner | `src/devenv/provision/` |
| Pipeline runner | `src/devenv/pipeline/` + ADR 0001 |
| Artifact registry (local FS) | `src/devenv/registry/` + ADR 0002 |
| Trust via mgtls | `src/devenv/trust/` |
| System matrix | `tests/system/` (TC-23–TC-25) |
| Bootstrap checklist | `checklists/host-bootstrap.md`, `docs/user/bootstrap.md` |

## Task ledger

### Tasks 0–8 (+ 1b, 8b)

Contract-first docs; bootstrap + verify; schemas/config/secrets; host registry; targets/capacity; orchestrators `local_fs`+`docker` then remaining eight; GuestOS drivers; CLI/MCP parity; TUI + HTTP/Web; host-stack provisioner.

### Task 9 — Pipeline runner

- `src/devenv/pipeline/` — PipelineSpec stages; `verify_script` requires `PASS` (TC-06).
- Surfaces: `pipeline run|status`; example `pipelines/devenv-self.yaml`.
- Boundary: [ADR 0001 — iacforge](adr/0001-iacforge-boundary.md).

### Task 10 — Artifact registry (local FS)

- `target/devenv/registry/` blobs + refs; `registry publish|pull`.
- [ADR 0002](adr/0002-artifact-registry-backend.md); remote Nexus/OCI deferred.
- Guide: [`docs/user/registry.md`](../../docs/user/registry.md).

### Task 11 — Trust via mgtls

- `trust doctor|sign|verify`; env-injected `DEVENV_SIGNING_IDENTITY`.
- Aggregate `doctor` includes soft `data.trust`.
- Guide: [`docs/user/trust.md`](../../docs/user/trust.md).

### Task 12 — Live system matrix

- `tests/system/` TC-23 (ref matrix digests), TC-24 (BSD ready handle), TC-25 (k8s dry-run / counted skip).
- Live cells: `DEVENV_SYSTEM=1` + local inventory.

### Task 13 — Local bootstrap checklist

- Committed example: `config/devenv.local.yaml.example`.
- Checklist: [`checklists/host-bootstrap.md`](checklists/host-bootstrap.md).
- Operator guide: [`docs/user/bootstrap.md`](../../docs/user/bootstrap.md).
- Tests: `tests/unit/test_bootstrap_local.py` (example loads; gitignore; warn points at example).
- Lab verify criterion: real `config/devenv.local.yaml` present and **uncommitted**.

### Task 14 — As-built closeout

This document. Maturity tables in `docs/purpose.md`, `docs/HANDOFF.md`, and the public README reflect Tasks 0–14 complete for the control-plane milestone.

### Follow-on — Lab discovery (ADR 0003)

- **Option C (built):** lab catalog HTTP (`devenv-lab-catalog`, `:8790`) + MCP `devenv_lab_catalog` / `devenv_lab_catalog_get`; LAN bind requires `DEVENV_LAB_TOKEN` (Bearer). Guide: [`docs/user/lab-discovery.md`](../../docs/user/lab-discovery.md).
- **Option B (built):** authenticated full LAN MCP/HTTP (`devenv-lan`, `:8791`, catalog id `devenv.mcp.lan`) exposing all `COMMANDS` via `POST /api/command`.

## Deviations (still true)

- Orchestrator/Guest maturity attribute named `maturity` (not `status`).
- Driver domain types remain split across `orchestrators/types.py` and `guests/types.py`.
- Schemas loaded from `spec/.../contracts` via path / `DEVENV_CONTRACTS_DIR`.
- Contract doctor probes a platform from `driver.platforms` (not hard-coded linux).
- Trust v1: HMAC over digests keyed by `DEVENV_SIGNING_IDENTITY`; CA issue/apply stays in `mgtls`.
- `deploy` / `manage` through dispatch reach `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`; cluster via `config.context`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold); other orchestrators are driver+contract tested. A local-only orchestrator whose `driver.platforms` excludes the local OS returns `unsupported_platform`.

## Explicitly still planned (not this milestone)

| Item | Notes |
|---|---|
| Broader `deploy` / `manage` beyond `local_fs`, `docker`, `libvirt`, `kubernetes`, `parallels`, `qemu_bsd`, `tart`, and `proxmox` | Drivers exist (`cvm`, `iacforge`); not routed by dispatch yet. Live `pvesh` wiring for `proxmox` is also not built |
| Keychain / vault injection | Env/`path_env` names only today |
| Optional mDNS `_devenv._tcp` | Deferred |
| `manage logs|exec`, guest `ssh/provision` CLI | Drivers have primitives; surfaces deferred |
| Keychain / vault secret resolution | Env-only injection ships |
| Perf / stress tiers | Names reserved; few/no stages yet |

## Invariants

1. No secrets in git — env / `path_env` names only.
2. No personal hostnames in committed docs/config — `host_types` only.
3. Facade over substrate tools — do not reimplement `cvm` / `*-devvm` / `mgtls` PKI.
4. Smallest-fit capacity scheduling.
5. Skipped ≠ passed (`pytest -rs`; verify one-line gate).
