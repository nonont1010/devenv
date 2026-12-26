---
status: READY — keychain secret_refs, LAN spend gate and accurate status are done
next: decide whether devenv-lan should be read-only by default
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-26

**Status:** local `PASS 63/63`  
**Branch:** `main`  
**Background:** none

## 1. Goal (user words)

"go with your recommendations: OS keychain, local-only opt-in, accurate status, skip mDNS"

## 2. Done

- `secret_refs` `keychain: true` (registry, trust); never read for network callers.
- `cvm` / `iacforge` deploy/destroy refused over authenticated `devenv-lan` without `DEVENV_LAB_ALLOW_SPEND=1`.
- `status` says `running` only when the backend confirms it (contract updated).

## 3. Dead ends / limits

- The LAN gate is not a boundary: `build` with `command`, `pipeline.run`, `registry pull` with `dest`, and caller-chosen `token_env` + `base_url` give a token holder command execution, file writes and env-var disclosure.
- Verify-host details are kept out of this public repo.
- Repo-wide `ruff` has many pre-existing findings; compare changed files only.
- Keychain, VM, tart, cvm, iacforge and kubernetes checks are fake-runner tested only.

## 4. Uncommitted files

None.

## 5. Open questions

- Should authenticated LAN callers be limited to read-only commands unless the server opts in?
- `spec/.../contracts/orchestrator.md` says `qemu_bsd` wraps `win-devvm/bsd-vm.sh`; the driver calls `provision.sh` / `vm.sh`. Unverified.
- Config hosts use `os_family: macos`; drivers use `darwin`. Matters once remote hosts are wired.
- Older commits (including `d8899fc`, mislabelled, with `graphify-out/`) stay unless a history rewrite is approved.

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
