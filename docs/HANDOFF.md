---
status: COMPLETE — Tasks 0–14 closed; lab discovery C built
next: optional follow-up — full LAN MCP (option B); also remote registry, build/test, deploy non-local_fs
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv control plane — 2026-11-29

**Status:** COMPLETE for the Tasks 0–14 milestone. Lab discovery catalog (**option C**) is documented/built; **next optional product follow-up** is full LAN MCP (**option B**). Also planned: remote Nexus/OCI registry, standalone `build`/`test`, broader `deploy`/`manage` dispatch, keychain/vault.

## Done (with evidence)

- Tasks 0–12 as previously recorded (surfaces, provisioner, UI, pipeline, registry, trust, system matrix).
- **Task 13:** `config/devenv.local.yaml.example`, bootstrap checklist + [`docs/user/bootstrap.md`](user/bootstrap.md), `tests/unit/test_bootstrap_local.py`.
- **Task 14:** [`spec/.../as-built.md`](../spec/01-software-dev-environment/as-built.md) closeout.
- Verify: `scripts/verify.sh --tier smoke,unit,integration,contract,security,system` → `PASS 46/46`.

## Invariants (do not regress)

1. **No secrets in git** — only env/`path_env` names.
2. **No personal hostnames** in committed docs/config — use `host_type`s.
3. Facade over existing tools; do not reimplement `cvm` / `*-devvm` / `mgtls` PKI.
4. Capacity: smallest-fit.
5. Maturity attribute is `maturity` (not `status`).
6. **Skipped ≠ passed**.

## Resume / extend

1. `uv sync --extra dev --extra ui`
2. `cp config/devenv.local.yaml.example config/devenv.local.yaml` (if needed) + edit
3. `scripts/verify.sh --tier smoke,unit,integration,contract,security,system`
4. Optional next product work: **full LAN MCP (B)** ([ADR 0003](../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md), [lab-discovery](user/lab-discovery.md)); remote registry driver; `build`/`test` surfaces; wire more orchestrators through `deploy`.

As-built: [`spec/01-software-dev-environment/as-built.md`](../spec/01-software-dev-environment/as-built.md)
