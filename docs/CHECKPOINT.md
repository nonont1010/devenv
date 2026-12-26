---
status: READY — tart dispatch committed (`5eb9082`) and pushed
next: proxmox through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-25

**Status:** tart slice committed as `5eb9082`; local `verify.sh` `PASS 59/59` (2026-12-25)  
**Branch:** `main`, pushed to `origin/main` (`5eb9082` + checkpoint docs commit)  
**Background:** none

## 1. Goal (user words)

"check with work on remote first, update, if relevant then : go tart" (fetch showed nothing new).

## 2. Done

- `dispatch.py`: `tart` in `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS`; `_runner` hook builds `TartDriver`.
- `tart.py` fixes: failed `tart set` deletes the clone; replacing stops then deletes the old VM and aborts if delete fails; state dir removed before the replacement clone, so a failed clone reports `stopped`.
- `cli.py` help; new `tests/unit/test_dispatch_tart.py`; parity test; not-dispatchable examples now `proxmox`; docs + CHANGELOG.

## 3. Failed / dead ends

- Verify-host details are kept out of this public repo.
- Repo-wide `ruff` has many pre-existing findings; compare changed files only.
- tart, parallels, qemu_bsd are fake-runner tested only (no macOS host).

## 4. Uncommitted files

None.

## 5. Still planned

1. proxmox (scaffold driver), then cvm, iacforge.
2. Keychain / vault secret provider injection; optional mDNS.
   Known gap: `local_fs` via MCP defaults to a mkdtemp workdir.

Open question from this slice: tart deploy never starts the VM, yet `status` reports `running` (documented, unchanged).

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
git status && git diff --stat
```
