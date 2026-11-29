# Pipelines

Run a declarative `PipelineSpec` (see `spec/01-software-dev-environment/contracts/pipeline.schema.json`) with stages gated on `scripts/verify.sh` where applicable.

**Invariant:** for `verify_script` (and any stage with a `verify:` field), the stage passes only when the process exits 0 **and** stdout/stderr contains a line matching `^PASS`. Exit 0 without `PASS` fails (`skipped ≠ passed`).

## Example

```bash
# Self-check this repo (quick + unit verify tiers)
uv run devenv pipeline run pipelines/devenv-self.yaml

uv run devenv --json pipeline status devenv-self
```

State is written under `target/devenv/pipelines/<name>/state.json` (override with `--workdir`).

## CLI / MCP

| Surface | Form |
|---|---|
| CLI | `devenv pipeline run PATH` · `devenv pipeline status NAME` |
| MCP | `devenv_pipeline_run` · `devenv_pipeline_status` |

## vs iacforge

Pipelines orchestrate **verify/build/test/deploy stages** for a workload. Declarative infra plan/apply stays in [iacforge](https://github.com/bsommers/iacforge) — see [ADR 0001](../../spec/01-software-dev-environment/adr/0001-iacforge-boundary.md).
