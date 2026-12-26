---
status: READY — tart dispatch committed (`5eb9082`) and pushed
next: proxmox through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-25

**Branch:** `main`, pushed to `origin/main` (`5eb9082` + checkpoint docs commit)  
**Evidence:** local `PASS 59/59` (smoke,unit,integration,contract,security,system)  
**Resume:** read `docs/CHECKPOINT.md`, run `git status`.

## Shipped earlier

- `61dd239` docker via dispatch (local daemon only; CLI `--port/--env/--restart`).
- `8bd6c83` libvirt via dispatch (local host only; stable state dir; CLI `--config-json`, `manage --workdir`).
- `0d4e8b6` kubernetes via dispatch (local `kubectl`; cluster via `config.context`, recorded in `state.json`).

- `5243dce` parallels + qemu_bsd via dispatch; adds `unsupported_platform` (exit 6) from `driver.platforms`.

## Latest: tart via dispatch (`5eb9082`)

Local macOS host only, stateful under `<repo>/target/devenv/tart/`. Driver failure paths fixed (see checkpoint). Deploy does not start the VM.

## Next

1. proxmox, cvm, iacforge; then keychain/vault, optional mDNS.

## Exact next command

```bash
git status && git diff --stat
```
