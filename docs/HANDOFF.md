---
status: READY — devenv-lan read-only by default
next: nothing pending; devenv-lan is read-only by default
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-26

**Branch:** `main`, pushed to `origin/main`  
**Evidence:** local `PASS 63/63` (smoke,unit,integration,contract,security,system)  
**Resume:** read `docs/CHECKPOINT.md`, run `git status`.

## Latest

OS keychain fallback for `secret_refs`, opt-in for network `cvm`/`iacforge` deploys, and `status` reporting only what the backend confirms (see CHANGELOG).

Network callers of `devenv-lan` are now read-only unless the server opts in.

## Next

See checkpoint §5.
