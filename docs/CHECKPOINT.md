---
status: READY — kubernetes deploy/manage dispatch committed (`0d4e8b6`), not pushed
next: push, then parallels through dispatch
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-21

**Status:** READY — kubernetes slice gated on om1 (`PASS 55/55 48s`), committed as `0d4e8b6`  
**Branch:** `main` @ `0d4e8b6` + checkpoint docs commit; ahead of `origin/main` (LICENSE `2512384` + kubernetes slice + docs) — **not pushed**  
**Background:** none

## 1. Goal (user words)

"go docker" (shipped `61dd239`), "go libvirt" (shipped `8bd6c83`), then "continue" → kubernetes through `deploy` / `manage` dispatch (`0d4e8b6`).

## 2. Done (with evidence)

- Decision (agent's, reversible): kubernetes `host_id` keeps meaning "machine running the tool" → local only, like docker/libvirt. The cluster is picked by optional `config.context` (regex `^[A-Za-z0-9][A-Za-z0-9._@:/-]{0,252}$`, passed as `kubectl --context=<ctx>` before the subcommand), stored in `state.json` and reused by status/logs/exec/destroy and by redeploy's prior delete. Without it kubectl uses the kubeconfig's current context. Context is only added to the config digest when set, so old state stays idempotent.
- `dispatch.py`: kubernetes in `_DISPATCH_ORCHS`, `_LOCAL_ONLY_ORCHS`, `_STATEFUL_ORCHS` (stable `<repo>/target/devenv`, handle confinement); `_runner` hook → `KubernetesDriver(runner=…)`.
- `kubernetes.py`: `context` config key; `_target` returns `(ns, name, context)`; `_fake_kubectl` skips `--context=`.
- `cli.py`: help text only (`--config-json`, `--workdir` mention kubernetes).
- Tests: new `tests/unit/test_dispatch_kubernetes.py`; parity test `test_kubernetes_dry_run_same_shape_across_surfaces`; not-dispatchable examples now `parallels`.
- Docs swept (16 files + CHANGELOG Unreleased); new manual section "Deploy to Kubernetes" in `docs/usermanual/04-deploy-and-manage.md`.
- **Verify:** om1 scratch `~/src/software_dev/devenv-verify-docker`, `scripts/verify.sh --tier smoke,unit,integration,contract,security,system` → `PASS 55/55 48s`.

## 3. Failed / dead ends (do not repeat)

- om1 main checkout has local edits — do not overwrite; use the scratch dir (it has its own `.git`; rsync with `--exclude .git --exclude .venv --exclude target`).
- Fresh scratch dir needs `uv sync --all-extras`.
- Repo-wide `ruff check src tests` has ~130 pre-existing findings; compare changed files only.

## 4. Uncommitted files

None (after the checkpoint docs commit).

## 5. Still planned

1. Push `main` (needs user OK; includes their LICENSE commit).
2. Other orchestrators through dispatch: parallels next; then qemu_bsd, tart, proxmox, cvm, iacforge.
   Known gap: `local_fs` via MCP still defaults to a mkdtemp workdir (non-stable state).
3. Keychain / vault secret provider injection.
4. Optional mDNS (`_devenv._tcp`).

## 6. Invariants

1. No secrets / personal hostnames in committed config or docs.
2. Facade over substrates; uniform envelope on all surfaces.
3. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN` (LAN MCP exposes `deploy`, so docker/libvirt/kubernetes deploy is reachable remotely with the token).
4. Skipped ≠ passed. 5. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.

## 7. Next command

```bash
git status && git log --oneline origin/main..HEAD
```

Then push if approved, and start parallels via dispatch.
