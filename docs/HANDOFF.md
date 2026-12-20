---
status: READY — libvirt dispatch verified (om1 PASS 54/54), uncommitted
next: commit libvirt slice; then kubernetes through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-19

**Branch:** `main` @ `654a061` + uncommitted libvirt slice  
**Evidence:** om1 `PASS 54/54 25s` (smoke,unit,integration,contract,security,system)  
**Resume:** read `docs/CHECKPOINT.md`, verify `git status`, then commit (if user approves) and pick the next orchestrator.

## Shipped this cycle (`61dd239`)

- `deploy` / `manage status|destroy` dispatch to `docker` (local daemon only; non-local `host_id` → `invalid_input`).
- CLI `deploy --port C:H --env K=V --restart POLICY`.
- Tests: `tests/unit/test_dispatch_docker.py`, parity cases in `tests/contract/test_surface_parity.py`.
- Docs + CHANGELOG updated.

## In progress (uncommitted): libvirt via dispatch

- Local host only; default state dir `<repo>/target/devenv`; handle ids confined to `<workdir>/libvirt/`.
- CLI `deploy --config-json`, `manage status|destroy --workdir`.
- Tests `tests/unit/test_dispatch_libvirt.py`; docs + CHANGELOG updated.

## Key paths

- Dispatch routing: `src/devenv/core/dispatch.py` (`_driver`, `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`)
- Docker driver: `src/devenv/orchestrators/docker.py`; fake: `src/devenv/orchestrators/runner.py` (`FakeDocker`)
- CLI: `src/devenv/surfaces/cli.py` (`deploy_cmd`, `_split_pair`)

## Dead ends

- om1: no `--exclude .git`; don't touch the main om1 checkout (local edits); scratch dir needs `uv sync --all-extras`.

## Next

1. Commit + push the libvirt slice (if user approves).
2. Next orchestrator via dispatch: kubernetes (context-scoped).
3. Keychain/vault; optional mDNS.

## Exact next command

```bash
git status && git diff --stat
```
