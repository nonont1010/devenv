---
status: READY TO COMMIT — option B verified PASS 49/49 on om1
next: user-requested commit; then streamable MCP / remote registry / build+test
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-12-14

**Status:** Option B (`devenv-lan`) implemented and verified. Uncommitted on `main`. Last tag: `v0.1.0`.

## Done this session

- Shared lab auth helper: `src/devenv/surfaces/lab_auth.py`
- LAN MCP/HTTP surface: `src/devenv/surfaces/lan_mcp_http.py` + script `devenv-lan` (`:8791`)
- Catalog `devenv.mcp.lan` → `available` / `transport: lan_mcp`
- Security + contract tests; docs/ADR/as-built/changelog/README/checkpoint updated
- Verify on om1: `PASS 49/49 29s` (smoke,unit,integration,contract,security,system)

## Still planned (product)

- Streamable/SSE MCP over LAN
- Remote Nexus/OCI registry; standalone `build`/`test`; broader `deploy`/`manage`

## Next command

Ask to commit, or continue with the next product slice.
