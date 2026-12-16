---
status: Option B verified — awaiting commit
next: commit on request; then streamable MCP / remote registry / build+test
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-14

**Status:** Tasks 0–14 closed at `v0.1.0`. **Option B** verified green; changes uncommitted on `main`.

## Evidence

- om1: `scripts/verify.sh --tier smoke,unit,integration,contract,security,system` → `PASS 49/49 29s`

## This session

- `devenv-lan` — full tool set over HTTP with same Bearer/bind rules as catalog
- Entry: `pyproject.toml` script `devenv-lan`
- Catalog entry `devenv.mcp.lan` is `available`

## Invariants (do not regress)

1. **No secrets in git** — only env/`path_env` names.
2. **No personal hostnames** in committed docs/config — use `host_type`s.
3. Facade over existing tools; do not reimplement `cvm` / `*-devvm` / `mgtls` PKI.
4. Capacity: smallest-fit.
5. Maturity attribute is `maturity` (not `status`).
6. **Skipped ≠ passed**.
7. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN` (catalog + lan).

## Resume

1. Commit when asked.
2. Next product slices: streamable/SSE MCP; remote registry; `build`/`test`; non-`local_fs` deploy.
