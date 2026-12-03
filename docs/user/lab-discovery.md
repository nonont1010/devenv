# Lab discovery catalog

Thin **discovery** surface so agents can find lab capabilities without opening the full control plane. **Built (option C):** catalog HTTP + two MCP tools. **Planned (option B):** authenticated LAN MCP exposing the full `COMMANDS` set ([ADR 0003](../../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md)).

## What it is / is not

| Is | Is not |
|---|---|
| A catalog of lab services (stdio MCP, registry, trust, pipeline, …) with connection hints | A second control plane or remote registry daemon |
| Env **names** and URLs / bind hints only | Secrets, kubeconfigs, PEM, or token **values** |
| Enough for agents to learn *how* to connect | Full `dispatch` / all MCP tools over the LAN (that is **B**) |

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

Configure MCP stdio the same way when supported. For LAN catalog discovery until option B lands, use HTTP:

```bash
curl -s -H "Authorization: Bearer $DEVENV_LAB_TOKEN" \
  http://LAB_HOST:8790/lab/catalog
```

### Grok / other agents

Prefer stdio MCP on the lab machine. Use catalog HTTP only for discovery across hosts.

## Path to option B (full LAN MCP)

| Milestone | Status | Notes |
|---|---|---|
| **C** — lab catalog | **Built** | HTTP `:8790` + `devenv_lab_catalog*` tools |
| **B** — `devenv.mcp.lan` | **Planned** | Same Bearer / bind rules; full `COMMANDS` over authenticated LAN HTTP (optional streamable MCP later) |

When B ships, catalog entries can gain `transport: lan_mcp`. Optional mDNS (`_devenv._tcp`) remains deferred.

## Related

- Decision: [ADR 0003](../../spec/01-software-dev-environment/adr/0003-lab-discovery-mcp.md)
- Registry ops: [user/registry](registry.md)
- Surfaces overview: [Manual ch. 6](../usermanual/06-surfaces-cli-mcp-tui-web.md)
- Maturity: [Purpose](../purpose.md#maturity-at-a-glance)
