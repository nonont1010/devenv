# Tasks (executable checklist)

| Task | Depends on | Verify |
|---|---|---|
| 0 Docs + diagrams (no personal hostnames) | — | docs link check; no lab DNS in `docs/` / `config/devenv.yaml` |
| 1 Bootstrap + verify.sh | — | `scripts/verify.sh --quick` |
| 1b Host stack provisioner (CLI/config/MCP) | 1,8 | `scripts/verify.sh --tier unit,contract,security`; dry-run provision against fixture |
| 2 Schemas + config merge + secrets reject | 1 | `scripts/verify.sh --only schema,config` |
| 3 Host registry (host_types + fixtures) | 2 | `scripts/verify.sh --tier smoke,unit` |
| 4 Targets + capacity scheduler | 2 | `scripts/verify.sh --quick` |
| 5 Orchestrators local_fs + docker | 3,4 | `scripts/verify.sh --tier smoke,unit,integration,contract,security` |
| 6 GuestOS drivers | 3 | `scripts/verify.sh --tier unit,contract` |
| 7 Remaining orchestrators | 5,6 | `scripts/verify.sh --tier contract,integration` |
| 8 CLI + MCP parity | 5 | `scripts/verify.sh --quick` |
| 8b TUI + HTTP/Web surfaces | 8 | `test_surface_parity.py` (CLI+MCP); `test_http_surface.py`; TUI unit smoke |
| 9 Pipeline runner | 8,4 | `scripts/verify.sh --tier integration` |
| 10 Artifact registry | 5 | `scripts/verify.sh --tier unit,security` |
| 11 Trust via mgtls (env-injected) | 3,10 | doctor smoke |
| 12 Live system matrix | 7,9,11 | `scripts/verify.sh` |
| 13 Local bootstrap checklist | 3 | `config/devenv.local.yaml` present (uncommitted) |
| 14 As-built | 12,13 | docs |

Details: [plan.md](plan.md). Secrets: [contracts/secrets.md](contracts/secrets.md). Capacity: [contracts/capacity.md](contracts/capacity.md).
