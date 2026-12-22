---
status: READY — kubernetes dispatch committed (`0d4e8b6`, om1 PASS 55/55), not pushed
next: push (with LICENSE commit `2512384`), then parallels through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-21

**Branch:** `main` @ `0d4e8b6` (+ this docs refresh), ahead of `origin/main` by the LICENSE commit `2512384` and the kubernetes slice  
**Evidence:** om1 `PASS 55/55 48s` (smoke,unit,integration,contract,security,system)  
**Resume:** read `docs/CHECKPOINT.md`, verify `git status`, push if the user agrees, then pick the next orchestrator.

## Shipped earlier

- `61dd239` docker via dispatch (local daemon only; CLI `--port/--env/--restart`).
- `8bd6c83` libvirt via dispatch (local host only; stable state dir; CLI `--config-json`, `manage --workdir`).

## Shipped (`0d4e8b6`): kubernetes via dispatch

- `host_id` = machine running `kubectl` (local only). Cluster = optional `config.context` → `kubectl --context=…`, validated (no leading `-`), recorded in `state.json`, reused by status/logs/exec/destroy and by redeploy's prior delete.
- Stateful like libvirt: default workdir `<repo>/target/devenv`; handle ids confined to `<workdir>/kubernetes/`.
- Tests `tests/unit/test_dispatch_kubernetes.py`; parity dry-run shape; not-dispatchable examples moved to `parallels`. Docs + CHANGELOG swept.

## Key paths

- Dispatch routing: `src/devenv/core/dispatch.py` (`_driver`, `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS`)
- Drivers: `src/devenv/orchestrators/{docker,libvirt,kubernetes}.py`; fakes in `runner.py`
- CLI: `src/devenv/surfaces/cli.py` (`deploy_cmd`)

## Dead ends

- om1: don't touch the main om1 checkout (local edits); use scratch `~/src/software_dev/devenv-verify-docker` (has its own `.git`; rsync with `--exclude .git --exclude .venv --exclude target`), scratch needs `uv sync --all-extras`.

## Next

1. Push `main` (includes the user's LICENSE commit).
2. Next orchestrator via dispatch: parallels, then qemu_bsd, tart, proxmox, cvm, iacforge.
3. Keychain/vault; optional mDNS. Known gap: `local_fs` via MCP defaults to a mkdtemp workdir.

## Exact next command

```bash
git status && git log --oneline origin/main..HEAD
```
