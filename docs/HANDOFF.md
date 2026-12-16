---
status: Follow-ups verified — committing
next: non-local_fs deploy dispatch; keychain/vault; mDNS optional
depends: [cvm, iacforge, lin-devvm, win-devvm, gha-vm-runners, build-tooling, mgtls]
---

# Handoff — devenv — 2026-12-15

**Evidence:** om1 `PASS 52/52 28s` (smoke,unit,integration,contract,security,system).

## This session

1. Option B pushed: `feat(lan): …` (`3ec73f8`)
2. Streamable MCP on `devenv-lan` `/mcp`
3. OCI registry `--backend oci --base-url` (token required)
4. Standalone `devenv build` / `devenv test`

## Invariants

1. No secrets in git.
2. No personal hostnames in committed docs/config.
3. Facade over substrates.
4. Off-loopback lab surfaces require `DEVENV_LAB_TOKEN`.
5. Skipped ≠ passed.
6. OCI remote always requires `DEVENV_REGISTRY_TOKEN`.
