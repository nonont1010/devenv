---
status: IN PROGRESS — needs resume
next: `scripts/verify.sh --tier smoke,unit,integration,contract,security` then Task 9 (pipeline runner)
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv control plane — 2026-11-28

**Docs suite:** Root [`README.md`](../README.md) is the public front door (hero, showcase gallery, quick start, surfaces, doc map, invariants); [`docs/README.md`](README.md) remains the navigational hub for architecture, operator guides, and spec links.

**Status:** IN PROGRESS — needs resume (Tasks 0–8b + 1b done; linux-rolling-01 SSH trust blocks live provision; 9–14 open)

## Done (with evidence)

- Contract-first plan in `spec/01-software-dev-environment/` (plan, contracts, capacity, secrets).
- Public-safe `config/devenv.yaml` + gitignored `config/devenv.local.yaml`.
- Docs: `docs/architecture/*`, `docs/user/*` (no personal hostnames).
- Package + gate: `pyproject.toml`, `scripts/verify.sh`, `src/devenv/{core,orchestrators,guests}/`.
- GuestOS (Task 6): 7 drivers registered.
- Orchestrators (Task 7): 10 drivers — `local_fs`, `docker`, `libvirt`, `parallels`, `qemu_bsd`, `tart`, `kubernetes`, `proxmox` (scaffold), `cvm`, `iacforge`.
- Surfaces (Task 8): `src/devenv/surfaces/cli.py`, `mcp_server.py`, core `dispatch.py`, TC-22 `tests/contract/test_surface_parity.py`.
- Provisioner wiring (Task 1b): `provision.host` in `dispatch.py`, `devenv provision host`, `devenv_provision_host`, `tests/contract/test_provision_surface.py`, `docs/user/provisioning.md`.
- UI surfaces (Task 8b): `tui.py` (`devenv-tui`), `http_api.py` (`devenv-serve`), `web/`, `tests/contract/test_http_surface.py` (TUI smoke only).
- Verify: `scripts/verify.sh --tier smoke,unit,integration,contract,security` → `PASS 25/25 3s` (includes TC-22 surface parity).

## Invariants (do not regress)

1. **No secrets in git** — only env/`path_env` names.
2. **No personal hostnames** in committed docs/config — use `host_type`s.
3. Facade over existing tools; do not reimplement `cvm` / `*-devvm` backends.
4. Capacity: smallest-fit (`lint_smoke`→`nano`, large compiles→`large`/`xlarge`).
5. Guest/orchestrator maturity attribute is `maturity` (not `status`).

## Deviations / gotchas

- `maturity` attr (not `status`) on drivers.
- Types split across `orchestrators/types.py` and `guests/types.py` — unify when convenient.
- Schemas via `spec/.../contracts` / `DEVENV_CONTRACTS_DIR`.
- Guest/orch tool roots via env (`DEVENV_LIN_DEVVM_ROOT`, `DEVENV_WIN_DEVVM_ROOT`, `DEVENV_CVM_ROOT`, `DEVENV_KUBECONFIG`, …).
- Contract doctor probes `sorted(driver.platforms)[0]`, not hard-coded linux.
- `proxmox` orchestrator + `openbsd_qemu`/`linux_proxmox` guests are scaffolds.

## Next steps (exact order)

1. `uv sync --extra dev --extra ui`
2. `scripts/verify.sh --tier smoke,unit,integration,contract,security` → expect `PASS …`
3. **linux-rolling-01 SSH trust (blocks live Task 1b provision):** authorize the farm host's SSH public key on the rolling-workstation host (see `config/devenv.local.yaml`), then `devenv provision host --host linux-rolling-01`.
4. **Task 9:** pipeline runner (`pipeline run|status`).
5. Then registry (10), trust/mgtls (11), live system (12).

Task list: `spec/01-software-dev-environment/tasks.md`  
As-built: `spec/01-software-dev-environment/as-built.md`