---
status: IN PROGRESS — needs resume
next: Task 10 artifact registry (`publish`/`pull`); then trust/mgtls (11), live system (12)
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Checkpoint — devenv — 2026-11-28

**Docs suite:** Root [`README.md`](../README.md) landed as the documentation front door; operator/architecture content unchanged under `docs/`.

**Status:** IN PROGRESS — needs resume (Tasks 0–9 + 1b/8b done)

## Done (with evidence)

- Tasks 0–8 complete. Full handoff: [`docs/HANDOFF.md`](HANDOFF.md).
- Orchestrators: 10 drivers under `src/devenv/orchestrators/`.
- Guests: 7 drivers under `src/devenv/guests/`.
- Surfaces: `dispatch.py`, `surfaces/cli.py`, `surfaces/mcp_server.py`, `tests/contract/test_surface_parity.py` (TC-22).
- Task 1b: provisioner surfaces wired; core in `src/devenv/provision/`; `tests/contract/test_provision_surface.py`.
- UI surfaces (8b): `surfaces/tui.py`, `surfaces/http_api.py`, `web/`, `test_http_surface.py`.
- Task 9: `src/devenv/pipeline/`, `pipelines/devenv-self.yaml`, ADR 0001 iacforge boundary.
- `scripts/verify.sh --tier smoke,unit,integration,contract,security` → `PASS 35/35`.

## Next steps

1. **Task 10** artifact registry (`publish`/`pull`).
2. Then trust/mgtls (11), live system matrix (12).
