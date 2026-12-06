# Local lab bootstrap

Bind your machines to committed `host_types` and confirm the verify gate before claiming the lab is green.

## Steps

```bash
# 1. Local inventory (gitignored — never force-add)
cp config/devenv.local.yaml.example config/devenv.local.yaml
# edit hosts / reach.ssh / tooling_paths

# 2. Env names (values stay local)
cp .env.example .env
# export or fill DEVENV_* / GITHUB_TOKEN as needed

# 3. Install + smoke
uv sync --extra dev --extra ui
scripts/verify.sh --quick

# 4. Prove local file stays out of git
git check-ignore -v config/devenv.local.yaml
```

Work host-type items in [`spec/.../checklists/host-bootstrap.md`](../../spec/01-software-dev-environment/checklists/host-bootstrap.md). Use [`tests/fixtures/lab.local.yaml`](../../tests/fixtures/lab.local.yaml) for offline CLI demos:

```bash
uv run devenv --local tests/fixtures/lab.local.yaml hosts list
uv run devenv --local tests/fixtures/lab.local.yaml doctor
```

## Opt-in live system tier

```bash
DEVENV_SYSTEM=1 scripts/verify.sh --tier system
```

Offline dry-run cells always run; live BSD/k8s cells skip unless tools and inventory are ready (skipped ≠ passed — reasons show with `pytest -rs`).

## Related

- [Configuration & secrets](configuration.md)
- [Quickstart](quickstart.md)
- [TESTING](../TESTING.md)
