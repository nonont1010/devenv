---
status: IN PROGRESS — needs resume
next: `scripts/verify.sh --tier smoke,unit,integration,contract,security` then Task 9 (pipeline runner)
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-11-28

**Docs suite:** Root [`README.md`](../README.md) landed as the documentation front door; operator/architecture content unchanged under `docs/`.

**Status:** IN PROGRESS — needs resume

## Done (with evidence)

- Tasks 0–8 complete. Full handoff: [`docs/HANDOFF.md`](HANDOFF.md).
- Orchestrators: 10 drivers under `src/devenv/orchestrators/`.
- Guests: 7 drivers under `src/devenv/guests/`.
- Surfaces: `dispatch.py`, `surfaces/cli.py`, `surfaces/mcp_server.py`, `tests/contract/test_surface_parity.py` (TC-22).
- Task 1b: provisioner surfaces wired; core in `src/devenv/provision/`; `tests/contract/test_provision_surface.py`.
- UI surfaces (8b): `surfaces/tui.py`, `surfaces/http_api.py`, `web/`, `test_http_surface.py`.
- `scripts/verify.sh --tier smoke,unit,integration,contract,security` → `PASS 25/25 3s` (2026-11-28, incl. TC-22).

## Next steps

1. Re-run verify (command in frontmatter).
2. Resume at **Task 9** (pipeline runner) per `spec/01-software-dev-environment/tasks.md`.