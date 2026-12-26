---
status: READY — every orchestrator is routed through deploy/manage
next: keychain/vault secret provider (design first)
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-26

**Status:** orchestrator dispatch complete; local `PASS 59/59`  
**Branch:** `main`, pushed to `origin/main`  
**Background:** none

## 1. Goal (user words)

"Keep going on all the work, the mergers and such. Only [stop] if you need to ask me something and need my decision. coordinate with other agents and work in branches, remotes, etc as needed"

## 2. Done

- tart, proxmox, cvm, iacforge routed; all ten orchestrators dispatchable.
- cvm and iacforge drivers fixed against the real CLI source (not run live).
- `graphify-out/` untracked (`be82bc9`); it remains in history at `d8899fc`, which is also mislabelled "tart" and carries proxmox.

## 3. Dead ends / limits

- Verify-host details are kept out of this public repo.
- Repo-wide `ruff` has many pre-existing findings; compare changed files only.
- VM, cvm and iacforge drivers are fake-runner tested only.

## 4. Uncommitted files

None.

## 5. Still planned

1. Keychain / vault secret provider injection (design choice: which backends, how referenced).
2. Optional mDNS (`_devenv._tcp`).
3. Known gap: `local_fs` via MCP defaults to a mkdtemp workdir.

Open questions:

- Non-scaffold drivers report `running` from the local record (tart never starts the VM; a cvm task has finished). Changing this changes the driver contract.
- A LAN token holder can now trigger `cvm` agent runs (spends money) and `iacforge apply` on the host.
- `spec/.../contracts/orchestrator.md` says `qemu_bsd` wraps `win-devvm/bsd-vm.sh`; the driver calls `provision.sh` / `vm.sh`. Unverified.
- Config hosts use `os_family: macos`; drivers use `darwin`. Matters once remote hosts are wired.
- Earlier commits of the checkpoint and handoff name the private verify host; removing that needs a history rewrite.

## 6. Invariants

1. No secrets / personal hostnames in committed config or docs.
2. Facade over substrates; uniform envelope on all surfaces.
3. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN`.
4. Skipped ≠ passed. 5. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.
6. Core never hard-codes a platform per driver: it enforces `driver.platforms`.

## 7. Next command

```bash
git status && git log --oneline -3
```
