# Lab discovery catalog

Thin **discovery** surface so agents can find lab capabilities. **Built (option C):** catalog HTTP + two MCP tools. **Built (option B):** authenticated LAN MCP/HTTP (`devenv-lan`) exposing the full `COMMANDS` set ([ADR 0003](../../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md)).

## What it is / is not

| Is | Is not |
|---|---|
| A catalog of lab services (stdio MCP, registry, trust, pipeline, LAN MCP, …) with connection hints | A second registry daemon |
| Env **names** and URLs / bind hints only | Secrets, kubeconfigs, PEM, or token **values** |
| Enough for agents to learn *how* to connect | Streamable/SSE MCP (deferred); mDNS (deferred) |

Registry content stays under devenv: the catalog lists it as an entry; use existing `devenv_registry_publish` / `devenv_registry_pull` (stdio MCP) or local CLI/HTTP.

## Run the catalog HTTP server

Loopback default (token optional for local DX):

```bash
uv run devenv-lab-catalog
# listens on 127.0.0.1:8790
```

Useful paths (placeholders only — never commit real hostnames):

```bash
# Loopback
curl -s http://127.0.0.1:8790/lab/catalog

# LAN bind — ONLY when DEVENV_LAB_TOKEN is set; send Bearer
export DEVENV_LAB_TOKEN=…   # value from your local env; never commit
# bind beyond loopback only with the token present (implementation refuses unauthenticated LAN)
curl -s -H "Authorization: Bearer $DEVENV_LAB_TOKEN" \
  http://LAB_HOST:8790/lab/catalog
```

**Network callers are read-only by default** (hosts, targets, orchestrators, guests, doctor, deployment and pipeline status, catalog). Everything else, and the `?root=` / `?local=` overrides, returns `authz` unless the server sets `DEVENV_LAB_ALLOW_WRITE=1`. `cvm` and `iacforge` deploy/destroy also need `DEVENV_LAB_ALLOW_SPEND=1`. The OS keychain is never read for network callers. With writes allowed, the token is full trust: `build` and `pipeline.run` execute commands.

**Threat model:** loopback may stay token-optional. Binding off-loopback **requires** `DEVENV_LAB_TOKEN` and `Authorization: Bearer …`. Do not document or operate an unauthenticated non-loopback bind.

## MCP tools (stdio still primary)

On the same machine, prefer the existing stdio MCP server. Catalog tools:

| Tool | Role |
|---|---|
| `devenv_lab_catalog` | List catalog entries |
| `devenv_lab_catalog_get` | Fetch one entry by id |

When an entry is the artifact registry, call `devenv_registry_*` tools — discovery does not re-implement publish/pull.

### Cursor (`~/.cursor/mcp.json` style)

```json
{
  "mcpServers": {
    "devenv": {
      "command": "uv",
      "args": ["run", "--directory", "/ABS/PATH/TO/devenv", "python", "-m", "devenv.surfaces.mcp_server"]
    }
  }
}
```

### Claude Code

Same `mcpServers` stdio block as Cursor (command `uv`, args pointing at this repo’s `devenv.surfaces.mcp_server`).

### Antigravity / AGY

Configure MCP stdio the same way when supported. For LAN discovery + dispatch:

```bash
# Catalog
curl -s -H "Authorization: Bearer $DEVENV_LAB_TOKEN" \
  http://LAB_HOST:8790/lab/catalog

# Full control plane (option B)
curl -s -H "Authorization: Bearer $DEVENV_LAB_TOKEN" \
  http://LAB_HOST:8791/api/tools
curl -s -H "Authorization: Bearer $DEVENV_LAB_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"hosts.list","args":{}}' \
  http://LAB_HOST:8791/api/command
```

### Grok / other agents

Prefer stdio MCP on the lab machine. Use catalog HTTP for discovery across hosts; use `devenv-lan` for authenticated remote dispatch.

## Option B — full LAN MCP/HTTP

| Milestone | Status | Notes |
|---|---|---|
| **C** — lab catalog | **Built** | HTTP `:8790` + `devenv_lab_catalog*` tools |
| **B** — `devenv.mcp.lan` | **Built** | `devenv-lan` on `:8791`; same Bearer / bind rules; tools via `POST /api/command`, read-only for network callers by default |

```bash
uv run devenv-lan                  # 127.0.0.1:8791; token optional on loopback
export DEVENV_LAB_TOKEN=…          # required for non-loopback bind
uv run devenv-lan --host 0.0.0.0   # LAN; Bearer required
```

Catalog entry `devenv.mcp.lan` is `available` with `transport: lan_mcp` and `mcp_url` (`/mcp`). Streamable MCP: `POST /mcp` with JSON-RPC (JSON or SSE). Optional mDNS (`_devenv._tcp`) remains deferred.

## Related

- Decision: [ADR 0003](../../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md)
- Registry ops: [user/registry](registry.md)
- Surfaces overview: [Manual ch. 6](../usermanual/06-surfaces-cli-mcp-tui-web.md)
- Maturity: [Purpose](../purpose.md#maturity-at-a-glance)
