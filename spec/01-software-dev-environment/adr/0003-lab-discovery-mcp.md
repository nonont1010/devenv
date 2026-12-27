# ADR 0003: Lab discovery MCP (catalog first; full LAN surface next)

## Status

Accepted (2026-12-03). Option B shipped 2026-12-14 (`devenv-lan`).

## Context

Agents (Cursor, Claude Code, Antigravity/AGY, Grok) need a way to **find** lab capabilities. Today MCP is **stdio-only** and HTTP is **loopback-only / unauthenticated**. A LAN-open full control plane (option B) is desirable soon, but shipping B first expands the threat model before discovery semantics exist.

Option **C** (chosen): ship a thin **lab catalog / discovery** surface first. Registry and other tools appear as catalog entries; agents learn how to connect. Option **B** (full authenticated devenv MCP/HTTP on the LAN) follows immediately as a second milestone.

## Decision

1. **Catalog is the first network-facing product.** A small MCP + HTTP surface lists lab services (`devenv` stdio MCP, artifact registry, trust, pipeline, …) with connection hints — never secrets.

2. **Auth required off-loopback.** Binding beyond `127.0.0.1` requires `DEVENV_LAB_TOKEN` (Bearer). Unauthenticated LAN access remains forbidden.

3. **Registry stays content under devenv.** Discovery points at existing `registry.publish|pull` (stdio MCP tools / local HTTP). No second registry daemon in v1.

4. **Path to B (next).** Same auth + bind rules; expose the full `dispatch` / MCP tool set over authenticated LAN HTTP (and optional streamable MCP). Catalog entries gain `transport: lan_mcp` when B ships.

5. **No personal hostnames in committed discovery docs.** Use `host_types` / placeholders (`LAB_HOST`, `127.0.0.1`).

## Consequences

**Positive**

- Agents can discover lab tooling without opening the whole control plane yet.
- Clear auth gate before LAN exposure.
- B reuses catalog auth/bind conventions.

**Negative / trade-offs**

- Two-step rollout (C then B); agents may need a second config update for full tools.
- mDNS/Bonjour automatic discovery deferred (config snippets + well-known HTTP first).

## Follow-ups (B)

| Item | Notes |
|---|---|
| Authenticated LAN MCP/HTTP for all `COMMANDS` | **Done** — `devenv-lan` (`:8791`); same Bearer token; default bind still loopback |
| Streamable/SSE MCP if clients require it | **Done** — `POST|GET /mcp` on `devenv-lan` (JSON or SSE) |
| Optional mDNS `_devenv._tcp` | Optional; not required for C |

## Invariants

- No secrets in git or catalog payloads (env **names** and URLs only).
- Loopback may stay token-optional for local DX; LAN bind requires token.
- Catalog never embeds kubeconfigs, PEM, or registry token values.

**Update 2026-12-26:** authenticated `devenv-lan` callers are read-only unless the server sets `DEVENV_LAB_ALLOW_WRITE=1`.
