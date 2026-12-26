# Contract: Secrets & credential injection

## Invariant

**No secret material may be stored in the git repository.** This includes passwords, API tokens, private keys, kubeconfig client keys, registry passwords, cloud access keys, and signing material.

## Allowed in committed config

| Allowed | Example |
|---|---|
| Environment **variable names** | `REGISTRY_TOKEN_ENV: DEVENV_REGISTRY_TOKEN` |
| Public endpoints / non-secret URLs | `https://registry.example.invalid` |
| Public key fingerprints (not private keys) | `ssh-ed25519 AAAAC3…` only if already public |
| Paths to **local** secret files outside the repo | `~/.config/devenv/kubeconfig` (path only) |

## Forbidden in committed config

- Literal tokens, passwords, PEM/PRIVATE KEY blocks
- Base64-encoded credentials
- `.env` files with values (`.env.example` with empty placeholders only)
- Host-local passwords in `config/devenv.yaml`

## Injection model

```
config (committed)          runtime env / OS keychain / vault
─────────────────          ────────────────────────────────
secret_refs:
  registry_token:            DEVENV_REGISTRY_TOKEN=***
    env: DEVENV_REGISTRY_TOKEN
  github_token:
    env: GITHUB_TOKEN        # or GH_TOKEN; never written back
  ssh_key:
    path_env: DEVENV_SSH_KEY_PATH
```

Resolution order for each `secret_ref`:

1. Process environment variable named in `env` / `path_env`.
2. OS keychain lookup if `keychain: true`: service `devenv`, account = the ref name (macOS `security`, Linux `secret-tool`). Never for network callers.
3. Optional `identity-disc-vault` / `cvm --vault` broker for guest jobs.
4. Else: typed error `authz` or `missing_tool` — **never** prompt-write into the repo.

## Surfaces

- CLI/MCP must accept env inheritance; `--token` flags that take literal secrets are **rejected** (use `--token-env NAME`).
- Pipeline stages declare `secret_refs: [github_token]` ; runner injects into child env for the stage only.
- Guests: secrets stay in memory (`cvm --vault`) or SSH agent forwarding; not written to guest disk by default.

## Tests

| ID | Assert |
|---|---|
| TC-SEC-01 | `rg` / security scan of repo tree finds no PEM private keys or `AKIA`/`ghp_` patterns in tracked files |
| TC-SEC-02 | Loading config with inline `password:` fails validation |
| TC-SEC-03 | Deploy with missing `DEVENV_REGISTRY_TOKEN` returns `authz`/`missing_tool`, exit ≠ 0 |
| TC-SEC-04 | `.gitignore` includes `config/devenv.local.yaml`, `.env`, `**/*.pem`, `**/kubeconfig` |
