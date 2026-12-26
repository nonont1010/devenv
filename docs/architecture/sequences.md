# Architecture Sequence Flows

> **Status note:** This page documents the full design. Local FS registry is built — [registry](../user/registry.md); remote Nexus/OCI planned. Trust via mgtls is built — [trust](../user/trust.md). Live system matrix is built (`tests/system/`, opt-in live via `DEVENV_SYSTEM=1`). Not yet built: `build`, `test`, `manage logs|exec`, guest `ssh/provision` commands, keychain/vault secret resolution. Pipeline runner is built — [pipelines](../user/pipelines.md). `deploy`/`manage` dispatch to `local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), and `tart` (local macOS host only). See [Architecture → as-built vs planned](../architecture.md#as-built-vs-planned).

This document traces the six primary runtime workflows in `devenv`: **build**, **test**, **deploy**, **manage**, **secret injection**, and **capacity placement**.

---

## 1. Build Flow (`devenv build`)

Builds a repository for a declared `BuildTarget`, placing the job according to its `task_profile`, injecting only declared runtime secrets, and returning a content-addressed `ArtifactRef`.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Engineer / Agent / CI
    participant Surface as CLI / MCP Adapter
    participant Core as devenv.core.dispatch
    participant Cfg as Config Merger & Validator
    participant Sched as Capacity Scheduler
    participant Sec as SecretRef Resolver
    participant Run as Runner (Target Host / Guest)
    participant Reg as Artifact Store / Local Cache

    Caller->>Surface: build --repo org/app --target linux.amd64.docker
    Surface->>Core: Command(build, repo, target)
    Core->>Cfg: Load devenv.yaml + devenv.local.yaml
    Cfg-->>Core: Validated LabConfig + Target(linux.amd64.docker)
    Core->>Sched: place(target, task_profile=unit_fast)
    Sched-->>Core: Placement(host_id=linux-farm-01, capacity=micro)
    Core->>Sec: resolve([github_token])
    Sec-->>Core: Stage-scoped env map (in memory)
    Core->>Run: Execute build command with scoped env
    Run-->>Core: Build output + sha256 digest
    opt Sign & SBOM stage configured
        Core->>Sec: resolve([signing_identity])
        alt signing_identity present
            Core->>Run: Sign artifact (cosign / gpg / mgtls)
            Run-->>Core: Signature + SBOM URI
        else signing_identity missing
            Core-->>Core: Record warning or missing_tool (if required)
        end
    end
    Core->>Reg: Record ArtifactRef(kind, name, version, sha256:...)
    Reg-->>Core: ArtifactRef URI
    Core-->>Surface: DevenvCommandEnvelope(ok=true, data=ArtifactRef)
    Surface-->>Caller: JSON / formatted output (exit_code=0)
```

---

## 2. Test & Verify Gate Flow (`devenv test` / `verify_script`)

Runs tiered verification suites or a consumer repository's `scripts/verify.sh` gate, enforcing the **skipped ≠ passed** invariant and emitting structured stage events.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Engineer / Pipeline
    participant Core as devenv.core.dispatch
    participant Sched as Capacity Scheduler
    participant Run as Runner (Target Host / Guest)
    participant Verify as scripts/verify.sh
    participant Events as Event Sink (.devenv/events.jsonl / MQTT)

    Caller->>Core: test --repo org/app --verify "scripts/verify.sh --quick"
    Core->>Sched: place(task_profile=unit_fast or integration)
    Sched-->>Core: Placement(host_id, capacity_class)
    Core->>Run: Invoke verify command in repo workdir
    Run->>Verify: Execute verification tiers
    Verify-->>Run: One-line status (PASS|FAIL) + counts (passed/failed/skipped)
    Run-->>Core: ExecResult(exit_code, stdout, stderr)

    alt exit_code == 0 and summary == PASS
        Core->>Events: Emit devenv.stage.finished (ok=true, skipped_count)
        Core-->>Caller: Envelope(ok=true, exit_code=0, warnings=[skipped notes])
    else exit_code != 0 or summary == FAIL
        Core->>Events: Emit devenv.stage.finished (ok=false)
        Core-->>Caller: Envelope(ok=false, exit_code!=0, error=dependency_fault/internal)
    end
```

---

## 3. Deploy Flow (`devenv deploy`)

Deploys an `ArtifactRef` to a target through the target's `OrchestratorDriver`. Enforces tool readiness (`doctor`), workdir confinement, `dry_run` safety, and digest-based idempotency.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Engineer / Agent / Pipeline
    participant Core as devenv.core.dispatch
    participant Reg as Orchestrator Registry
    participant Drv as OrchestratorDriver (e.g. docker / local_fs / k8s)
    participant Run as Injected Runner
    participant State as .devenv/<stack>/<driver>/

    Caller->>Core: deploy --target linux.amd64.docker --artifact oci://... (sha256:...)
    Core->>Reg: lookup(target.orchestrator)
    alt Unknown orchestrator
        Reg-->>Core: Error(unknown_orchestrator)
        Core-->>Caller: Envelope(ok=false, error.code=unknown_orchestrator)
    else Driver found
        Reg-->>Core: OrchestratorDriver
        Core->>Drv: doctor(host)
        alt Missing required tool
            Drv-->>Core: ["docker not found in PATH"]
            Core-->>Caller: Envelope(ok=false, error.code=missing_tool)
        else Prerequisites satisfied
            Drv-->>Core: [] (ready)
            Core->>Drv: deploy(DeployRequest(target_id, host_id, artifact, config, workdir, dry_run))
            Drv->>State: Check existing handle & artifact+config digest
            alt Identical digest already deployed
                State-->>Drv: Existing DeploymentHandle
                Drv-->>Core: DeployResult(same handle, endpoints, warnings=["idempotent no-op"])
            else Dry run requested
                Drv-->>Core: DeployResult(planned handle, endpoints={}, warnings=["dry_run"])
            else New or updated digest
                Drv->>Run: Apply deployment via substrate CLI/API
                alt Runner succeeds
                    Run-->>Drv: Container/VM/Release ID + endpoints
                    Drv->>State: Atomically persist handle + digest
                    Drv-->>Core: DeployResult(handle, endpoints)
                else Mid-operation fault
                    Run-->>Drv: Non-zero exit / interruption
                    Drv-->>Core: Typed error (dependency_fault or partial_state)
                end
            end
            Core-->>Caller: DevenvCommandEnvelope(ok, data=DeployResult)
        end
    end
```

---

## 4. Manage Flow (`devenv manage status|logs|exec|destroy`)

Performs day-2 inspection, remote execution, and idempotent teardown against an existing `DeploymentHandle`.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Engineer / Agent
    participant Core as devenv.core.dispatch
    participant State as .devenv/<stack>/<driver>/
    participant Drv as OrchestratorDriver
    participant Run as Injected Runner

    Caller->>Core: manage <status|logs|exec|destroy> --handle <id>
    Core->>State: Load DeploymentHandle metadata
    State-->>Core: DeploymentHandle(orchestrator, target_id, host_id, id)
    Core->>Drv: Dispatch to handle.orchestrator

    alt verb == status
        Drv->>Run: Query live workload state
        Run-->>Drv: Phase, health, raw details
        Drv-->>Core: DeploymentStatus(phase, healthy, message, raw)
    else verb == logs
        Drv->>Run: Fetch logs (since, tail=200)
        Run-->>Drv: Log stream text
        Drv-->>Core: Logs payload
    else verb == exec
        Drv->>Run: Run argv with timeout_s
        Run-->>Drv: ExecResult(exit_code, stdout, stderr)
        Drv-->>Core: ExecResult
    else verb == destroy
        Drv->>Run: Tear down workload (force flag)
        alt Resource already absent
            Run-->>Drv: Not found
            Drv->>State: Ensure handle removed
            Drv-->>Core: No-op success (idempotent destroy)
        else Resource torn down
            Run-->>Drv: Removed
            Drv->>State: Remove handle state
            Drv-->>Core: Destroyed
        end
    end

    Core-->>Caller: DevenvCommandEnvelope(ok=true, data=...)
```

---

## 5. Secret Injection Flow (`contracts/secrets.md`)

Shows both load-time rejection of committed secret literals and runtime resolution through the 4-tier secret chain without persisting credentials onto ephemeral guest disks.

```mermaid
sequenceDiagram
    autonumber
    participant Loader as Config Loader
    participant File as devenv.yaml / devenv.local.yaml
    participant Stage as Pipeline Stage / Command
    participant Resolver as SecretRef Resolver
    participant Env as Process Env
    participant Keychain as OS Keychain (optional)
    participant Vault as identity-disc-vault / cvm --vault
    participant Child as Stage Subprocess / Guest

    Loader->>File: Read YAML documents
    File-->>Loader: Parsed mapping
    Loader->>Loader: Scan for forbidden keys / PEM / token literals
    alt Inline secret literal detected
        Loader-->>Stage: Reject with invalid_input (TC-SEC-02)
    else Clean (env / path_env names only)
        Loader-->>Stage: Validated secret_refs map
    end

    Stage->>Resolver: resolve(secret_refs=[registry_token])
    Resolver->>Env: Lookup DEVENV_REGISTRY_TOKEN
    alt Found in process environment
        Env-->>Resolver: Value (memory only)
    else Not in env & keychain: true
        Resolver->>Keychain: Lookup secret_ref
        alt Found in keychain
            Keychain-->>Resolver: Value (memory only)
        else Not found & vault enabled
            Resolver->>Vault: Request ephemeral broker handle
            alt Broker returns credential/session
                Vault-->>Resolver: Ephemeral in-memory handle
            else Unavailable
                Vault-->>Resolver: Missing
                Resolver-->>Stage: Typed error (authz or missing_tool)
            end
        end
    end

    Resolver->>Child: Inject into stage child env or in-memory guest vault
    Note over Child: Never written to git repo;<br/>never persisted to guest disk by default
```

---

## 6. Capacity Placement Flow (`contracts/capacity.md`)

Maps a workload's `task_profile` (or explicit `capacity_id`) to the smallest sufficient `CapacityProfile`, filters concrete hosts from local inventory, and selects a placement using the normative preference order.

```mermaid
sequenceDiagram
    autonumber
    participant Caller as Pipeline / Build / Deploy
    participant Sched as Capacity Scheduler
    participant Cat as Capacity Catalog (devenv.yaml)
    participant Inv as Host Inventory (devenv.local.yaml)
    participant Probe as Host Resource / Guest State

    Caller->>Sched: place(request: task_profile, target, required_roles)
    Sched->>Cat: Resolve task_profile -> CapacityProfile (or explicit capacity_id)
    Cat-->>Sched: CapacityProfile(id, vcpu_min, ram_gib_min, disk_gib_min, gpu, cloud)
    Note over Sched: Enforce smallest-fit invariant<br/>(e.g., lint_smoke -> nano, never xlarge)

    Sched->>Inv: Fetch concrete hosts matching target.preferred_host_types
    Inv-->>Sched: Candidate HostRecords

    loop For each candidate host
        Sched->>Probe: Check free vCPU/RAM, roles, arch, orchestrator/guest capability
        Probe-->>Sched: Eligible or filtered out
    end

    alt Warm compatible local guest exists
        Sched-->>Caller: Placement(warm_guest, host_id, capacity_id)
    else Same-arch local host has sufficient free pool
        Sched-->>Caller: Placement(local_pool_slice / sized_guest, host_id, capacity_id)
    else No local host fits & cloud burst enabled
        Sched->>Cat: Lookup cloud SKU equivalents[capacity_id]
        Cat-->>Sched: AWS / Azure / GCP instance list
        Sched-->>Caller: Placement(cloud_equivalent, sku_candidates, capacity_id)
    else No candidate available
        Sched-->>Caller: Error(code=dependency_fault, retryable=cloud_enabled)
    end
```
