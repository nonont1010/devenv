# Adversarial review of this plan (pre-implementation)

Reviewer stance: zero-context agent about to execute `plan.md`.

| # | Challenge | Resolution in plan |
|---|---|---|
| R1 | “Done” undefined for linux-rolling-01 | HostRecord + doctor; Task 13 blocks claiming full lab green |
| R2 | Duplicate cvm vs devenv backends | Constraint: devenv does not reimplement; `cvm` orchestrator is passthrough |
| R3 | iacforge already has providers — why devenv? | devenv adds **pipeline + multi-host routing + guest OS day-2 + verify**; may call iacforge |
| R4 | Kubernetes without cluster | TC-25 skip counted; doctor warns; not silent pass |
| R5 | Windows GUI tests | Exclusion in surfaces.md; known win-devvm trap |
| R6 | Race on parallel docker deploys | TC-16 stress |
| R7 | Schema drift vs iacforge | devenv contracts versioned `devenv/v1`; iacforge stacks remain `iacforge/v1` |
| R8 | Secondary Apple CI box / discrete GPU box omitted | proxmox-cp-01 fills control-plane role; a second Apple HostRecord is optional/future |
| R9 | Performance cliff: probing all hosts over SSH | Probe budget TC-26; `--local` default; remote opt-in |
| R10 | Dependency cycle Task 7 needs 6 and 5 | tasks.md DAG is acyclic |
| R11 | “Handle appropriately” language | Banned; every failure maps to envelope `error.code` |
| R12 | Registry choice undecided | Task 10 explicitly decides Nexus vs FS; until then local FS registry |
| R13 | Agent harness (`relay`) overlaps cvm | research D6: align/defer harness; do not dual-build |
| R14 | FreeBSD amd64 untested path | Seed target on linux-farm-01; system test may start scaffold until first green boot |
| R15 | Portal as sole HTTP host | **Resolved:** local `devenv-serve` (127.0.0.1) + `web/` UI ship in-tree; CLI+MCP parity via `test_surface_parity.py`, HTTP via `test_http_surface.py`; TUI smoke only. Optional `local-intranet-portal` plugin still aggregate-only |

**Verdict:** Plan is executable. First code milestone = Task 1–5 on linux-farm-01 without requiring linux-rolling-01 SSH.
