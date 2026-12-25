---
status: READY — parallels + qemu_bsd dispatch committed (`5243dce`) and pushed
next: tart through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-25

**Status:** READY — parallels + qemu_bsd slice committed as `5243dce`; local `verify.sh` `PASS 58/58` (2026-12-25)  
**Branch:** `main`, pushed to `origin/main` (`5243dce` + checkpoint docs commit)  
**Background:** none

## 1. Goal (user words)

"yes, push and go parallels + qemu_bsd".

## 2. Done (with evidence)

- Pushed `main` (`8eafd46..c832fee`).
- `dispatch.py`: `parallels` and `qemu_bsd` in `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS` (stable `<repo>/target/devenv`, handle confinement). New `_VM_FACADE_ORCHS` (`libvirt`, `parallels`, `qemu_bsd`): the `_runner` hook builds `type(driver)(runner, tool_root=_tool_root)`. No driver code changed.
- Decision (agent's, reversible): dispatch now enforces `driver.platforms` for every local-only orchestrator. If the local OS (`sys.platform`, normalised to `linux`/`darwin`/`windows`/`freebsd`/`openbsd`) is not listed, `deploy` and `manage.*` return `unsupported_platform` (exit 6) before anything runs, dry-run included. Reason: `parallels` is darwin-only and shares `DEVENV_WIN_DEVVM_ROOT` with libvirt's Windows guests, so a Linux box would otherwise run `provision.sh` with `HYPERVISOR=parallels`. This also changes shipped behaviour off the supported OS: `libvirt` off Linux and `kubernetes` on Windows now get `unsupported_platform` instead of a later failure. Test seam: `_platform` arg (MCP strips underscore keys; the CLI never sets it).
- `cli.py`: help text only (`--config-json`, `--workdir`).
- Tests: new `tests/unit/test_dispatch_parallels_qemu_bsd.py` (parametrized over both; asserts the env handed to the scripts: `HYPERVISOR`, `GUEST`, `VM_*`); libvirt unit tests pin `_platform` and gain an unsupported-platform case; parity tests for libvirt/parallels/qemu_bsd share one helper that asserts either the dry-run shape or `unsupported_platform` on all three surfaces; `_platform` is shown to be unreachable from MCP; not-dispatchable examples now `tart`.
- Docs swept (15 files + CHANGELOG Unreleased); new manual section "Deploy a VM with parallels or qemu_bsd" in `docs/usermanual/04-deploy-and-manage.md`.
- **Verify:** Linux verify host, `scripts/verify.sh --tier smoke,unit,integration,contract,security,system` → `PASS 56/56 32s` (55 stages before + the new unit stage). Real CLI there: `parallels --dry-run` → `unsupported_platform` exit 6; `qemu_bsd --dry-run` → handle under `target/devenv/qemu_bsd/`; `qemu_bsd` without `DEVENV_WIN_DEVVM_ROOT` → `missing_tool` exit 7, nothing written; `tart` → `dependency_fault` exit 8. `ruff` on the changed files: 25 findings before, 25 after.

## 3. Failed / dead ends (do not repeat)

- Verify-host name, paths and sync recipe are kept out of this public repo; they live in the agent's private notes.
- Repo-wide `ruff check src tests` has ~130 pre-existing findings; compare changed files only.
- No `win-devvm` checkout on the dev machine and no macOS host in the loop: parallels and qemu_bsd are fake-runner tested only. On Linux the parity test for parallels can only assert the `unsupported_platform` branch.

## 4. Uncommitted files

None.

## 5. Still planned

1. Other orchestrators through dispatch: tart next; then proxmox, cvm, iacforge.
   Known gap: `local_fs` via MCP still defaults to a mkdtemp workdir (non-stable state).
2. Keychain / vault secret provider injection.
3. Optional mDNS (`_devenv._tcp`).

Open questions found during this slice (not changed):

- `spec/.../contracts/orchestrator.md` says `qemu_bsd` wraps `win-devvm/bsd-vm.sh`; the driver (and the `freebsd_qemu` guest) call `provision.sh` / `vm.sh` with `GUEST=freebsd`. Unverified against the real tool.
- Config hosts use `os_family: macos`; drivers use `darwin` in `platforms`. Nothing maps one to the other yet (only tests build a `HostRecord`); it will matter when remote hosts are wired.
- Earlier commits of this file and `docs/HANDOFF.md` name the private verify host and are already pushed; removing them from history needs a rewrite the user has not asked for.

## 6. Invariants

1. No secrets / personal hostnames in committed config or docs.
2. Facade over substrates; uniform envelope on all surfaces.
3. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN` (LAN MCP exposes `deploy`, so docker/libvirt/kubernetes/parallels/qemu_bsd deploy is reachable remotely with the token).
4. Skipped ≠ passed. 5. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.
6. Core never hard-codes a platform per driver: it enforces `driver.platforms`.

## 7. Next command

```bash
git status && git diff --stat
```

Then start tart via dispatch.
