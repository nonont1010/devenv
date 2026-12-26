---
status: READY — proxmox dispatch pushed (`d8899fc`); graphify-out/ untracked
next: cvm through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-25

**Current (2026-12-26):** proxmox slice is pushed, inside `d8899fc` (mislabelled "tart"); local `PASS 60/60`. That commit also added `graphify-out/`; it is now untracked and ignored, but remains in history. Older "uncommitted" notes below are superseded.

**Status:** proxmox slice in the working tree; local `verify.sh` `PASS 60/60` (2026-12-25)  
**Branch:** `main`; last pushed slice is tart (`5eb9082`)  
**Background:** none

## 1. Goal (user words)

"continue to the next step for proxmox scaffold".

## 2. Done

- `dispatch.py`: `proxmox` in `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS`.
- `proxmox.py`: `status` with a record reports `unknown` / not healthy (was `running` / healthy, with no VM).
- CLI help, tests (`tests/unit/test_dispatch_proxmox.py`, parity; not-dispatchable examples now `cvm`), docs, CHANGELOG.

## 3. Failed / dead ends

- Live `pvesh` wiring is not built; this slice only routes the scaffold.
- Repo-wide `ruff` has many pre-existing findings; compare changed files only.

## 4. Uncommitted files

All of the proxmox slice (`git status`).

## 5. Still planned

1. cvm, iacforge through dispatch.
2. Keychain / vault secret provider injection; optional mDNS.
   Known gap: `local_fs` via MCP defaults to a mkdtemp workdir.

Still open from the tart slice: tart deploy never starts the VM, yet `status` reports `running` (documented, unchanged).

Open questions found during this slice (not changed):

- `spec/.../contracts/orchestrator.md` says `qemu_bsd` wraps `win-devvm/bsd-vm.sh`; the driver (and the `freebsd_qemu` guest) call `provision.sh` / `vm.sh` with `GUEST=freebsd`. Unverified against the real tool.
- Config hosts use `os_family: macos`; drivers use `darwin` in `platforms`. Nothing maps one to the other yet (only tests build a `HostRecord`); it will matter when remote hosts are wired.
- Earlier commits of this file and `docs/HANDOFF.md` name the private verify host and are already pushed; removing them from history needs a rewrite the user has not asked for.

## 6. Invariants

1. No secrets / personal hostnames in committed config or docs.
2. Facade over substrates; uniform envelope on all surfaces.
3. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN` (LAN MCP exposes `deploy`, so docker/libvirt/kubernetes/parallels/qemu_bsd/tart deploy is reachable remotely with the token).
4. Skipped ≠ passed. 5. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.
6. Core never hard-codes a platform per driver: it enforces `driver.platforms`.

## 7. Next command

```bash
git status && git log --oneline -3
```
