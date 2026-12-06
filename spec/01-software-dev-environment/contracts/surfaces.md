# Uniform surfaces

Every devenv capability is one core command; adapters are thin.

## Product surfaces

| Surface | Form |
|---|---|
| Core | `devenv.core.dispatch(Command) -> Envelope` |
| CLI | `devenv <verb> …` with `--json` emitting `envelope.schema.json` |
| MCP | tools with identical names/args (`devenv_hosts_list`, `devenv_deploy`, …) |
| TUI | `devenv-tui` — Textual (Python) thin adapter; unit smoke only (interactive, no full parity) |
| HTTP API | `devenv-serve` binds `127.0.0.1` only; JSON envelope on `/api/v1/*`; static Web UI from `web/` |
| Automation | Pipeline YAML + `scripts/verify.sh` stages |
| Discovery | `devenv --help`, TUI command palette, Web UI chrome, `build-tooling` skill cross-link |

**Substrate choices (recorded):** TUI = Textual (rejected ratatui, Rich-alone). Web = Vite/React/TS, shadcn-style chrome, [lumagrid](https://github.com/bsommers/lumagrid) for viz, [UI SDK](https://ui-sdk.dev/docs) (`@ui-sdk/react`) for interaction behaviors (tabs, combobox/typeahead). Optional `local-intranet-portal` plugin remains a future aggregate host, not required for local HTTP+Web.

## Core command set (v1)

| Command | Meaning |
|---|---|
| `hosts list\|probe\|doctor` | Host registry |
| `targets list\|show` | Build targets |
| `guests provision\|status\|ssh\|destroy` | GuestOSDriver ops |
| `build` | Produce ArtifactRef for a matrix cell |
| `test` | Run verify tiers / pipeline test stages |
| `deploy` | OrchestratorDriver.deploy |
| `manage status\|logs\|exec\|destroy` | Day-2 |
| `pipeline run\|status` | Full PipelineSpec |
| `registry publish\|pull` | Artifact store |
| `trust doctor\|sign\|verify` | mgtls trust smoke + env-injected digest signatures |
| `doctor` | Aggregate readiness (includes soft trust section) |
| `provision host` | Install/configure host dev stack (Task 1b) |

## Exclusions (explicit)

| Capability | Skipped surface | Reason |
|---|---|---|
| Interactive Parallels GUI view | MCP / API | Requires desktop session on apple-ws-01; CLI `guests view` only |
| Apple notarization submit | Automated pipeline until Developer ID present | Missing identity — `sign` stage reports `missing_tool` |
| Fork-PR self-hosted GHA | Any surface | Threat model: private repos only |

## Parity test rule

- `tests/contract/test_surface_parity.py` — CLI + MCP fakes: identical `data` + `exit_code`.
- `tests/contract/test_http_surface.py` — HTTP adapter envelope parity (local-only binding).
- TUI — unit/smoke tests only; full cross-surface parity is not asserted (interactive terminal).
