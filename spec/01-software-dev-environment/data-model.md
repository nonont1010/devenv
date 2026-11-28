# Data model

```
HostRecord 1---* CapabilityProbe
HostRecord 1---* GuestHandle
BuildTarget *---1 OrchestratorDriver
BuildTarget 0..1---0..1 GuestOSDriver
PipelineSpec 1---* Stage
Stage *---0..1 BuildTarget
Stage *---* HostRecord (runsOn)
build → ArtifactRef
deploy(ArtifactRef, BuildTarget, HostRecord) → DeploymentHandle
```

## On-disk layout (this repo + per host)

```
devenv/
  hosts/*.yaml              # HostRecord documents (apple-ws-01, linux-farm-01, linux-rolling-01, proxmox-cp-01)
  targets/*.yaml            # BuildTarget documents
  pipelines/*.yaml          # PipelineSpec for reference workloads
  contracts/                # schemas (copied/synced from spec during bootstrap)
  src/devenv/
    core/                   # dispatch, validation
    orchestrators/          # OrchestratorDriver adapters
    guests/                 # GuestOSDriver adapters
    surfaces/               # cli, mcp
  tests/{smoke,unit,integration,system,perf,stress,torture,security,contract}/
  scripts/verify.sh

# Per-run state (gitignored)
.devenv/<pipeline-or-stack>/<engine-or-driver>/
```

## Host defaults (seed)

| id | roles | preferred workloads |
|---|---|---|
| `apple-ws-01` | workstation, apple_ci | darwin native, windows.arm64, macos tart, freebsd/openbsd arm64 |
| `linux-farm-01` | vm_farm, cache | linux.* amd64 VMs, windows.amd64, docker amd64, local-ci, gha-vm-runners |
| `linux-rolling-01` | workstation, rolling_linux | Omarchy/Arch native validation; optional light runners |
| `proxmox-cp-01` | control_plane, registry, k8s_control | GitLab, Nexus/OCI, sccache, Kubernetes API |

## Event model (optional, PostOffice)

Pipeline stage transitions emit:

```json
{
  "type": "devenv.stage.finished",
  "pipeline": "bilterm-release",
  "stage": "build",
  "target": "windows.amd64.vm",
  "ok": true,
  "artifact_digest": "sha256:…"
}
```

Transport: MQTT topic `devenv/events` on PostOffice when enabled; otherwise JSONL under `.devenv/events.jsonl`.
