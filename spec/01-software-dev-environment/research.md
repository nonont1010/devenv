# Research & Decisions

## Options considered

### A. New monolith that reimplements VM/CI/provision
Rejected. `cvm` (13 backends, 372 tests), `iacforge` (provider ADR), `lin-devvm`/`win-devvm` already cover the hard parts.

### B. Only document + `build-tooling` INDEX expansion
Rejected as insufficient. Catalog helps agents find tools; it does not give uniform `build|test|deploy|manage` or orchestrator plugins.

### C. Anchor on Forgejo/Woodpecker (Gemini first draft)
Rejected for source-of-truth. GitHub + existing `gha-vm-runners`/`local-ci` + optional GitLab mirror matches inventory and trust model better. Forgejo remains a future optional mirror target via `iacforge`/`gitlab` patterns.

### D. Selected: **Facade + contracts over existing substrate**
`devenv` is a thin control plane:
- Host registry (extends `build-tooling`)
- Target & Orchestrator plugin contracts (extend `iacforge` ADR 0003 patterns; runtime backends may call `cvm` / `*-devvm` / kubectl)
- Pipeline definitions (build → test → sign → deploy → observe)
- Uniform surfaces (CLI / JSON / MCP)

## Decision log

| ID | Decision | Why |
|---|---|---|
| D1 | Keep GitHub as primary VCS; GitLab on `proxmox-cp-01` is mirror/backup | `local-cloning` + `gitlab` already exist; GMAC already multi-source |
| D2 | Prefer **local-ci** over hosted GHA minutes; self-hosted runners opt-in | Matches `gha-vm-runners` README current state |
| D3 | **linux-farm-01** = ephemeral VM farm; **proxmox-cp-01** = persistent services; **apple-ws-01** = Apple + interactive; **linux-rolling-01** = Omarchy/rolling | Hardware strengths + live probe |
| D4 | Orchestrator plugins follow `iacforge` ProviderAdapter purity (translate only); runners own side effects | Proven in ADR 0003; testable |
| D5 | Guest OS lifecycle for Linux/Windows/BSD stays in `lin-devvm` / `win-devvm`; devenv invokes their CLIs via adapters | Avoid forking mature provisioners |
| D6 | Agent sandboxes stay in `cvm`; devenv may schedule `cvm` as a runtime, not re-wrap every backend | cvm already has MCP + fleet daemon |
| D7 | Signing secrets via `mgtls` + `identity-disc-vault`; never bake keys into ephemeral guests | Existing threat model |
| D8 | Extensibility seam = `OrchestratorDriver` + `GuestOSDriver` + `HostCapability` schemas (this folder’s `contracts/`) | User requirement: add orchestrators/OSes later |
| D9 | Secrets only via env / keychain / vault; never in git | Public-repo + agent safety |
| D10 | Committed config uses `host_type`s; concrete hosts in gitignored `devenv.local.yaml` | Public GitHub without leaking lab DNS |
| D11 | Capacity profiles + task_profile scheduler; AWS/Azure/GCP SKU equivalents in catalog | Map compile vs lint to right size; cloud burst later |
| D12 | Parallel subagent execution for Tasks 0–5 with model routing | Docs=neon-high; scaffold=composer-fast; core/orch=sonnet-high |
| D13 | Declarative VM/container lifecycle lives in **iacforge**; devenv passthrough only—no second plan/apply engine | [ADR 0001](adr/0001-iacforge-boundary.md); docker/libvirt drivers stay local imperative beta |
| D14 | Artifact registry: **local FS now** (`target/devenv/registry/`); Nexus/OCI remote deferred | [ADR 0002](adr/0002-artifact-registry-backend.md); R12 |

## Mapping Gemini draft → this plan

| Gemini idea | Disposition |
|---|---|
| Role-split four machines | Kept; names corrected to `apple-ws-01`/`linux-farm-01`/`linux-rolling-01`/`proxmox-cp-01` |
| Forgejo on Intel box | Deferred; use GitHub + optional GitLab on `proxmox-cp-01` |
| Harbor registry | Prefer Nexus (`docker-nexus3`) or Forgejo packages later — decide in Task 8 |
| Tart + Parallels on Mac | Already on apple-ws-01; wire as drivers |
| Tailscale/WireGuard | Assumed LAN (`.local` / SSH config); mesh hardening is a later milestone |
| sccache / module proxies on control plane | Host on `proxmox-cp-01` or linux-farm-01 cache containers via `iacforge` docker provider |
