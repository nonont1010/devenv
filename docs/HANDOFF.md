---
status: READY — parallels + qemu_bsd dispatch committed (`5243dce`) and pushed
next: tart through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-25

**Branch:** `main`, pushed to `origin/main` (`5243dce` + checkpoint docs commit)  
**Evidence:** Linux verify host `PASS 56/56 32s` (smoke,unit,integration,contract,security,system)  
**Resume:** read `docs/CHECKPOINT.md`, run `git status`, then start tart via dispatch.

## Shipped earlier

- `61dd239` docker via dispatch (local daemon only; CLI `--port/--env/--restart`).
- `8bd6c83` libvirt via dispatch (local host only; stable state dir; CLI `--config-json`, `manage --workdir`).
- `0d4e8b6` kubernetes via dispatch (local `kubectl`; cluster via `config.context`, recorded in `state.json`).

## Latest: parallels + qemu_bsd via dispatch (`5243dce`)

- Both are `VmFacadeDriver` subclasses over the `win-devvm` scripts (`DEVENV_WIN_DEVVM_ROOT`), local host only, stateful like libvirt: default workdir `<repo>/target/devenv`, handle ids confined to `<workdir>/<orchestrator>/`.
- `parallels`: darwin only, default guest `windows11`, `HYPERVISOR=parallels`. `qemu_bsd`: linux or darwin, default guest `freebsd`, `HYPERVISOR=libvirt`.
- New rule in `_driver`: a local-only orchestrator whose `driver.platforms` lacks the local OS returns `unsupported_platform` (exit 6) for `deploy` and `manage.*`, dry-run included. Applies to docker/libvirt/kubernetes too. Tests simulate the OS with the `_platform` arg.
- Tests `tests/unit/test_dispatch_parallels_qemu_bsd.py`; parity helper `_assert_vm_dry_run_parity`; not-dispatchable examples moved to `tart`. Docs + CHANGELOG swept.

## Key paths

- Dispatch routing: `src/devenv/core/dispatch.py` (`_driver`, `_local_platform`, `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS`, `_VM_FACADE_ORCHS`)
- Drivers: `src/devenv/orchestrators/{docker,libvirt,kubernetes,parallels,qemu_bsd}.py`; fakes in `runner.py`
- CLI: `src/devenv/surfaces/cli.py` (`deploy_cmd`)

## Dead ends

- Verify-host details are not recorded in this public repo.
- parallels and qemu_bsd have only been exercised through the fake runner (no `win-devvm` checkout, no macOS host).

## Next

1. Next orchestrator via dispatch: tart, then proxmox, cvm, iacforge.
2. Keychain/vault; optional mDNS. Known gap: `local_fs` via MCP defaults to a mkdtemp workdir.

## Exact next command

```bash
git status && git diff --stat
```
