# ADR 0002: Artifact registry backend (local filesystem first)

## Status

Accepted (2026-11-28). OCI remote backend shipped 2026-12-15 (`--backend oci`).

## Context

Task 10 needs `registry publish` and `registry pull` so pipelines and operators can store and retrieve content-addressed artifacts without baking binaries into git. Adversarial review **R12** left the backend choice open: Nexus (or OCI remote) versus a local filesystem store.

A remote registry needs network reachability, credentials (`DEVENV_REGISTRY_TOKEN`), and operational ownership of Nexus/OCI. That blocks publish/pull for local and offline verify work. The CLI surface (`registry publish|pull`) should stay stable even if the storage backend changes later.

## Decision

1. **Ship a local filesystem registry now.** State lives under `target/devenv/registry/` (content-addressed **blobs** + named **refs**). Override root with the usual workdir conventions where surfaces already support them.

2. **Defer Nexus / OCI remote** to a later driver. The same `registry publish|pull` commands (CLI / MCP / HTTP dispatch) keep their contracts; only the backend implementation swaps.

3. **Auth policy.** For the local FS backend, `DEVENV_REGISTRY_TOKEN` is **optional** unless policy sets `require_token` (or an equivalent gate). A future remote backend **requires** the token. Secrets remain env/`secret_refs` only — never in git.

4. **Artifact shape.** Published records match `artifact.schema.json` (`kind`, `name`, `version`, `digest` as `sha256:…`, optional `uri` / `platform`).

## Consequences

**Positive**

- Unblocks Task 10 publish/pull and offline tests without infra.
- No secrets or personal registry hostnames in the public repo.
- Remote can land later without renaming surfaces.

**Negative / trade-offs**

- Local FS is not a multi-host shared store; operators must not treat `target/` as durable cross-machine infrastructure.
- Remote features (OCI tags, Nexus repos, network auth) stay out of scope until the remote driver exists.

**Invariants**

- No personal hostnames or literal tokens in ADRs or public docs.
- Blobs are content-addressed; refs map `name` + `version` (and pull-by-digest) to digests.
- Committed config continues to reference `secret_refs.registry_token` by env name only.

## Follow-ups

| Item | Owner | Notes |
|---|---|---|
| Nexus / OCI remote backend | devenv | **Done** — `--backend oci --base-url`; require `DEVENV_REGISTRY_TOKEN` |
| Wire surfaces if not already | devenv | **Done** — dispatch, CLI, MCP |
| Optional `require_token` for local FS | devenv | **Done** — `--require-token` |
| Full Nexus-specific API quirks | devenv | Optional; OCI Distribution path covers Harbor/Nexus-OCI |
