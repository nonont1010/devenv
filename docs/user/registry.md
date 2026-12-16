# Artifact registry (local filesystem)

Publish and pull content-addressed artifacts through a uniform `registry` surface. **Built:** local filesystem backend under `target/devenv/registry/`, and remote **OCI Distribution** via `--backend oci` ([ADR 0002](../../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md)).

## CLI

```bash
# Publish a file; name + version become a ref to the content digest (local FS)
uv run devenv registry publish PATH --name my-app --version 1.0.0

# Pull by name (latest matching ref / default version resolution) into a destination
uv run devenv registry pull my-app --dest /tmp/out

# Pin by version or digest
uv run devenv registry pull my-app --dest /tmp/out --version 1.0.0
uv run devenv registry pull my-app --dest /tmp/out --digest sha256:…

# Remote OCI (token required)
export DEVENV_REGISTRY_TOKEN=…   # never commit
uv run devenv registry publish PATH --name my-app --version 1.0.0 \
  --backend oci --base-url https://LAB_HOST:5000
uv run devenv registry pull my-app --dest /tmp/out --version 1.0.0 \
  --backend oci --base-url https://LAB_HOST:5000
```

Use `--json` for the full command envelope. MCP tools mirror dispatch: `devenv_registry_publish`, `devenv_registry_pull`.

## On-disk layout

Default root: `target/devenv/registry/` (gitignored under `target/`).

| Path | Role |
|---|---|
| `blobs/` | Content-addressed payload bytes keyed by `sha256:…` digest |
| `refs/` | Named pointers (`name` / `version` → digest) |

Do not commit registry contents. Treat the tree as local lab state, not shared durable infrastructure.

## Auth / token

| Backend | `DEVENV_REGISTRY_TOKEN` |
|---|---|
| Local filesystem (default) | **Optional**, unless policy enables `require_token` |
| OCI remote (`--backend oci`) | **Required** |

Config declares the env **name** only (`secret_refs.registry_token` → `DEVENV_REGISTRY_TOKEN`). Never put token values in YAML or git.

## Related

- Schema: [`artifact.schema.json`](../../spec/01-software-dev-environment/contracts/artifact.schema.json)
- Decision: [ADR 0002](../../spec/01-software-dev-environment/adr/0002-artifact-registry-backend.md)
- Maturity: [Purpose](../purpose.md#maturity-at-a-glance)
