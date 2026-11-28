# devenv

Facade control plane for build / test / deploy / manage across host types, containers, VMs, and Kubernetes — without reimplementing `cvm`, `iacforge`, or the `*-devvm` tools.

- **User + architecture docs:** [`docs/`](docs/README.md)
- **Contracts & plan:** [`spec/01-software-dev-environment/`](spec/01-software-dev-environment/)
- **Generic config (committed):** [`config/devenv.yaml`](config/devenv.yaml)
- **Local inventory (gitignored):** `config/devenv.local.yaml`

## Quick start

```bash
cp .env.example .env    # values stay local
uv sync --extra dev
scripts/verify.sh --quick
```

Secrets are **environment-injected only** (see [`contracts/secrets.md`](spec/01-software-dev-environment/contracts/secrets.md)). Hostnames belong in `devenv.local.yaml`, never in public docs.