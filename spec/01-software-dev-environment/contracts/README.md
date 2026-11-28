# Contracts index

Seams the control plane owns. Implementations live in adapters; core only dispatches.

| Contract | File | Consumed by |
|---|---|---|
| Host registry & probe | `host.schema.json` | `devenv doctor`, `devenv hosts` |
| Build target | `target.schema.json` | `devenv targets`, recipes |
| Orchestrator driver | `orchestrator.md` | deploy/manage adapters |
| Guest OS driver | `guest-os.md` | VM provision adapters |
| Pipeline / job | `pipeline.schema.json` | build/test/release |
| Artifact | `artifact.schema.json` | registry publish |
| Command result envelope | `envelope.schema.json` | all CLI/API/MCP surfaces |
| Surface parity | `surfaces.md` | adapters + parity tests |
| Host stack provisioner | `provisioner.md` | remote/local toolchain install |
| Secrets injection | `secrets.md` | config loader, CI, MCP |
| Capacity / cloud SKUs | `capacity.schema.json`, `capacity.md` | scheduler, pipelines |

Upstream contracts we **reuse unchanged**:
- `iacforge/v1` Stack (`iacforge` stack-spec)
- `cvm` backend + agent driver contracts
- `mgtls.yaml` apply model
- `scripts/verify.sh` one-line `PASS|FAIL` gate (layered-verification-gates)
