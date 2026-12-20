---
status: READY — libvirt deploy/manage dispatch implemented + verified, UNCOMMITTED
next: commit+push libvirt slice; then kubernetes through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-19

**Status:** READY — libvirt slice gated on om1 (`PASS 54/54 25s`); uncommitted (docker slice `61dd239` already pushed)  
**Branch:** `main` @ `654a061` + uncommitted libvirt slice  
**Background:** none

## 1. Goal (user words)

"go docker" (shipped `61dd239`), then "go libvirt" — wire libvirt through `deploy` / `manage` dispatch.

## 2. Done (with evidence)

- `src/devenv/core/dispatch.py`: `_local_fs_driver` → `_driver(c, name, host_id)`; `_DISPATCH_ORCHS = {local_fs, docker}`.
  Docker is local-daemon only: `host_id` must be `local`/`localhost`, else `invalid_input` (path `host_id`) — prevents a remote host id silently deploying locally.
  Test hook `_runner` (must have `.run`) injects `FakeDocker`; MCP already strips `_`-prefixed args.
- `src/devenv/surfaces/cli.py`: `deploy --port C:H` / `--env K=V` (repeatable), `--restart`.
- Tests: new `tests/unit/test_dispatch_docker.py` (roundtrip, idempotent redeploy/destroy, dry-run no runner calls, non-local host rejected, daemon down → retryable `dependency_fault`, missing CLI → `missing_tool`, invalid input, handle-id flag smuggling); `test_dispatch.py` now uses `libvirt` for the not-dispatchable case; `test_surface_parity.py` adds docker/libvirt error parity + docker dry-run shape across core/MCP/CLI.
- Docs swept (16 files incl. CHANGELOG Unreleased) to say `local_fs` + `docker`.
- **Verify:** om1 `scripts/verify.sh --tier smoke,unit,integration,contract,security,system` → `PASS 53/53 25s` (scratch dir `~/src/software_dev/devenv-verify-docker`, `uv sync --all-extras`).

### libvirt slice (uncommitted)

- `dispatch.py`: `libvirt` added to `_DISPATCH_ORCHS` and `_LOCAL_ONLY_ORCHS`; `_STATEFUL_ORCHS={libvirt}` default workdir `<repo>/target/devenv` (not mkdtemp: VM disks must not land on tmpfs `/tmp`, and idempotency needs a stable marker); `_confine_handle` refuses handle ids outside `<workdir>/libvirt/` (`invalid_input`, path `handle.id`). Test hooks `_runner` + `_tool_root`.
- `cli.py`: `deploy --config-json`; `manage status|destroy --workdir`.
- Tests: `tests/unit/test_dispatch_libvirt.py` (new); not-dispatchable examples moved to `kubernetes`; parity adds libvirt dry-run shape.
- Docs swept (16 files + CHANGELOG Unreleased).

## 3. Failed / dead ends (do not repeat)

- om1 rsync with `--exclude .git` breaks `test_bootstrap_local`.
- om1 main checkout is at `3ec73f8` with local edits (`.env.example`, `CHANGELOG.md`) — do not overwrite; use a scratch dir.
- Fresh scratch dir needs `uv sync --all-extras` (dev alone fails http/tui/oci stages: "Failed to spawn: pytest", then missing extras).

## 4. Uncommitted files

`src/devenv/core/dispatch.py`, `src/devenv/surfaces/cli.py`, `tests/unit/test_dispatch.py`, `tests/unit/test_dispatch_libvirt.py` (new), `tests/contract/test_surface_parity.py`, `README.md`, `CHANGELOG.md`, `docs/**`, `spec/01-software-dev-environment/as-built.md`, plus this checkpoint/handoff.

## 5. Still planned

1. Other orchestrators through dispatch (kubernetes next; then parallels, qemu_bsd, tart, proxmox, cvm, iacforge).
   Known gap: `local_fs` via MCP still defaults to a mkdtemp workdir (non-stable state).
2. Keychain / vault secret provider injection.
3. Optional mDNS (`_devenv._tcp`).

## 6. Invariants

1. No secrets / personal hostnames in committed config or docs.
2. Facade over substrates; uniform envelope on all surfaces.
3. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN` (note: LAN MCP exposes `deploy`, so docker deploy is reachable remotely with the token).
4. Skipped ≠ passed. 5. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.

## 7. Next command

```bash
git status && git diff --stat
git add src tests README.md CHANGELOG.md spec docs ':!docs/CHECKPOINT.md' ':!docs/HANDOFF.md' && git commit -m "feat(dispatch): route deploy/manage to libvirt orchestrator (local host)"
```
