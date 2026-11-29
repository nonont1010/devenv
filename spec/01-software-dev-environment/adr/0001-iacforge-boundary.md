# ADR 0001: devenv ↔ iacforge boundary

## Status

Accepted (2025-11-28)

## Context

The lab has two complementary systems:

- **devenv** — control plane for software development environments: host registry, capacity placement, uniform surfaces (CLI / MCP / HTTP / TUI), guest day-2 operations, host-stack provisioner, pipelines, and verification gates.
- **iacforge** — declarative infrastructure: Stack YAML → plan / apply / destroy / import via OpenTofu, Terraform, or Pulumi providers.

Both can touch VMs and containers. Without an explicit boundary, devenv risks growing a second plan/apply engine and duplicating provider logic already centralized in iacforge.

Today, `src/devenv/orchestrators/iacforge.py` is a thin **OrchestratorDriver** passthrough: `apply` and `destroy` only, with config keys `stack`, `provider`, `engine`, and `yes`. devenv also ships imperative **beta** drivers (`docker`, `libvirt`, and related facades) for local convenience.

## Decision

1. **Single declarative engine.** VM and container lifecycle that is **declarative and durable** belongs in **iacforge**. devenv **must not** implement its own plan/apply/state engine for Stack YAML or provider graphs.

2. **devenv owns placement; iacforge owns stacks.** devenv decides **where** work runs (host registry, capacity profiles, scheduling) and may invoke iacforge as an **OrchestratorDriver** passthrough. Stack definition, provider translation, and engine state stay in iacforge.

3. **Passthrough scope today.** The devenv `iacforge` driver delegates `deploy` → apply and `destroy` → destroy via the `iacforge` CLI. It does not interpret Stack YAML beyond forwarding paths and config.

4. **Imperative drivers are convenience, not the durable path.** devenv `docker` and `libvirt` orchestrator drivers are **local imperative convenience / beta**. They remain for fast lab workflows and contract tests. **Preferred path for durable, reproducible infra** is an iacforge Stack and the `iacforge` orchestrator driver—not ad-hoc `docker run` or one-off devvm scripts wired only through devenv.

5. **Adapter purity preserved.** Orchestrator drivers follow the same rule as iacforge ProviderAdapter (ADR 0003 in the iacforge repo): translate contract calls into substrate commands; inject a `Runner` for side effects; no business logic duplicated from iacforge.

## Consequences

**Positive**

- One place to evolve providers, engines, and Stack schema.
- devenv stays a thin control plane; fewer merge conflicts with iacforge releases.
- Clear guidance for agents and humans: durable infra → iacforge; placement and surfaces → devenv.

**Negative / trade-offs**

- Short local experiments may still use `docker` / `libvirt` drivers, which can drift from declared stacks unless users migrate to iacforge.
- Full parity (`plan`, `outputs`, `import`) is not yet exposed through devenv; callers may need the `iacforge` CLI directly until follow-ups land.

**Invariants**

- No second OpenTofu/Terraform/Pulumi runner inside devenv.
- Committed devenv config continues to use abstract `host_type`s; no personal hostnames in ADRs or public docs.

## Follow-ups

| Item | Owner | Notes |
|---|---|---|
| Expose `plan` on OrchestratorDriver or a dedicated command | devenv | Passthrough to `iacforge plan`; surface in envelope |
| Expose `outputs` after apply | devenv | Read-only query; no state mutation in driver |
| Expose `import` for brownfield stacks | devenv | Align with iacforge import UX |
| Capacity profile → generated Stack artifact | devenv + iacforge | Scheduler emits or selects Stack YAML; apply via existing driver |
| Document migration: docker/libvirt targets → iacforge stacks | docs | How-to without changing driver behavior |

None of the follow-ups above are implemented by this ADR; they are recorded for planning only.