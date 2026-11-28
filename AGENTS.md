# Agent notes (devenv)

## Verification

- **Contract:** `scripts/verify.sh` prints exactly one line: `PASS <passed>/<total> <secs>s` or `FAIL <failed>/<total>: <stages> -> target/verify/<stage>/fail.txt`, then exits `0` or `1`.
- On `PASS`, do not scrape logs. On `FAIL`, read `target/verify/<stage>/fail.txt` first (≤40 lines).
- Flags: `--quick` (smoke + unit), `--tier <csv>`, `--only <stage...>`, `--list`, `--status`, `--report`.
- Skipped tests are not passes; skipped counts must be visible in stage logs (`pytest -rs`).

## Secrets & config

- **Never** commit secrets, keys, kubeconfigs, or personal host inventory. `.env` is gitignored; copy from `.env.example`.
- `config/devenv.yaml` is the shared baseline; **`config/devenv.local.yaml`** (gitignored) merges on top for lab-specific overrides—no secrets in either committed file.

## Scope

- Prefer `uv run` when `uv` is available; otherwise `python -m pytest`.
- Details of orchestrators and core logic live under `src/devenv/` (owned by later tasks).