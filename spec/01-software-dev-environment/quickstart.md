# Quickstart (spec pointer)

Prefer the operator guide: [`docs/user/quickstart.md`](../../docs/user/quickstart.md).

Minimal path:

```bash
cp .env.example .env          # fill env var *values* locally; never commit
cp config/devenv.yaml config/devenv.local.yaml   # if missing; edit hosts
# map host_types → your machines (SSH, paths) — file is gitignored

uv sync --extra dev
scripts/verify.sh --quick     # expect: PASS n/n Ns

# After CLI lands (Task 8):
# devenv doctor
# devenv hosts list
# devenv targets list
```

Secrets: export names listed under `spec.secret_refs` in `config/devenv.yaml` (see `contracts/secrets.md`).
