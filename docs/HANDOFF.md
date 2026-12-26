---
status: READY — proxmox dispatch pushed (`d8899fc`); graphify-out/ untracked
next: cvm through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-25

**Current (2026-12-26):** proxmox slice is pushed, inside `d8899fc` (mislabelled "tart"); local `PASS 60/60`. That commit also added `graphify-out/`; it is now untracked and ignored, but remains in history. Older "uncommitted" notes below are superseded.

**Branch:** `main`; last pushed slice is tart (`5eb9082`)  
**Evidence:** local `PASS 60/60` with the uncommitted proxmox changes  
**Resume:** read `docs/CHECKPOINT.md`, run `git status`.

## Latest: proxmox via dispatch (uncommitted)

Local Linux host only, state under `<repo>/target/devenv/proxmox/`. Still a scaffold (no `pvesh`); `status` now reports `unknown`, not healthy.

## Next

1. Commit and push; then cvm, iacforge; then keychain/vault, optional mDNS.

## Exact next command

```bash
git status && git log --oneline -3
```
