# Trust via mgtls

Detach-sign and verify artifact digests using an **env-injected** signing identity. Substrate PKI (`mgtls` CA / SSH CA) stays in the `mgtls` tool; `devenv` resolves the binary and never accepts literal signing secrets on the CLI/MCP.

## Prerequisites

| Env | Role |
|---|---|
| `DEVENV_MGTLS_ROOT` | Path to the `mgtls` **binary** or a checkout (`bin/mgtls` / `mgtls` under the root). Else `mgtls` on `PATH`. |
| `DEVENV_SIGNING_IDENTITY` | Signing material (secret). Required for `trust sign` / `trust verify`. |

Declared in `config/devenv.yaml` as `tooling.mgtls.path_env` and `secret_refs.signing_identity` — **names only**.

## CLI

```bash
# Smoke-check mgtls binary + whether signing identity env is set
uv run devenv trust doctor

# Sign an artifact digest (scheme mgtls requires mgtls present)
uv run devenv trust sign --digest sha256:… --scheme mgtls

# Verify a detached signature value
uv run devenv trust verify --digest sha256:… --scheme mgtls --value <hex>

# Ad-hoc HMAC without requiring mgtls on PATH
uv run devenv trust sign --digest sha256:… --scheme ad_hoc
```

Use `--json` for the full command envelope. MCP: `devenv_trust_doctor`, `devenv_trust_sign`, `devenv_trust_verify`.

Aggregate `devenv doctor` includes a `trust` object and soft-warns when `mgtls` is missing (host readiness `ok` is unchanged).

## Schemes

| Scheme | Requires mgtls binary | Crypto (v1) |
|---|---|---|
| `mgtls` | Yes (`missing_tool` if absent) | HMAC-SHA256(digest, key=`DEVENV_SIGNING_IDENTITY`) |
| `ad_hoc` | No | Same HMAC; identity still required |

Signature shape matches `artifact.schema.json` (`scheme` + `value`), plus `digest` on the trust record. Cosign/gpg schemes are reserved in the schema; not implemented here.

## Authz

- Literal `signing_identity` / `token` / `password` args → `authz` (use env).
- Missing `DEVENV_SIGNING_IDENTITY` on sign/verify → `authz`.
- Missing `mgtls` on scheme `mgtls` → `missing_tool`.

## Related

- Schema: [`artifact.schema.json`](../../spec/01-software-dev-environment/contracts/artifact.schema.json) (`signatures[].scheme` includes `mgtls`)
- Secrets: [`contracts/secrets.md`](../../spec/01-software-dev-environment/contracts/secrets.md)
- Maturity: [Purpose](../purpose.md#maturity-at-a-glance)
