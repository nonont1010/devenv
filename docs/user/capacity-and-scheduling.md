# Capacity & Scheduling

> **Status note:** `place()` is a Python API (`devenv.core.capacity`); there is no capacity CLI/MCP command yet. See [manual ch. 3](../usermanual/03-hosts-targets-capacity.md#placement).

`devenv` schedules build, test, and deployment workloads by declaring a **`task_profile`** rather than hardcoding machine names or raw CPU/RAM numbers in every pipeline. The capacity scheduler translates each `task_profile` into a portable **`CapacityProfile`**, reserves resources on the best-fitting local host, and exposes equivalent **AWS, Azure, and GCP** instance SKUs for cost estimation or optional cloud burst.

---

## 1. Placement Decision Flow

```mermaid
flowchart TD
    REQ["Work Request<br/>(target_id, task_profile,<br/>optional capacity_id override)"]
    MAP["Resolve CapacityProfile<br/>task_profiles[task_profile] or capacity_id"]
    FIT["Smallest-Fit Guard<br/>Use minimum sufficient class<br/>(e.g. lint_smoke -> nano)"]
    FILTER["Filter Local Host Inventory<br/>1. Free vCPU >= vcpu_min & RAM >= ram_gib_min<br/>2. host.roles intersects required_roles<br/>3. host.arch matches target.arch<br/>4. host.capabilities cover orchestrator/guest"]
    WARM{"Warm compatible<br/>local guest?"}
    LOCAL{"Same-arch local<br/>host pool fits?"}
    CLOUD{"Cloud burst<br/>enabled?"}

    P_WARM["Place on Warm Guest<br/>(lowest latency)"]
    P_LOCAL["Reserve Local Host Slice /<br/>Size Guest (VM_VCPUS, VM_RAM_MB)"]
    P_CLOUD["Select Cloud Equivalent<br/>capacity[id].cloud.{aws|azure|gcp}"]
    FAULT["Return Typed Error:<br/>dependency_fault<br/>(retryable if cloud enabled)"]

    REQ --> MAP --> FIT --> FILTER --> WARM
    WARM -- "Yes" --> P_WARM
    WARM -- "No" --> LOCAL
    LOCAL -- "Yes" --> P_LOCAL
    LOCAL -- "No" --> CLOUD
    CLOUD -- "Yes" --> P_CLOUD
    CLOUD -- "No" --> FAULT
```

---

## 2. `task_profile` → `CapacityProfile` Mapping

Committed in `config/devenv.yaml` (`spec.task_profiles`) and standardized in [`contracts/capacity.md`](../../spec/01-software-dev-environment/contracts/capacity.md):

| `task_profile` | Typical Workload | Mapped `CapacityProfile` | Placement Notes |
|---|---|---|---|
| `lint_smoke` | `ruff`, formatting checks, `--help`, sub-second unit checks | `nano` | Local process or tiny container |
| `unit_fast` | Fast `pytest` / `cargo test` unit suites | `micro` | Small container or 1 vCPU VM |
| `integration` | Multi-component integration tests | `small` | Small VM or 2 vCPU container |
| `system_e2e` | Full `verify.sh`, browser QA, end-to-end stacks | `medium` | Dedicated guest VM |
| `compile_rust_large` | Large Rust/C++ workspaces, heavy SMT/linking | `large` | `linux_x86_vm_farm` or `apple_silicon_workstation`; high RAM |
| `compile_release_matrix` | Multi-target release builds | `xlarge` | Fan-out across hosts by architecture |
| `kernel_isolated` | `ptrace`, nested KVM, kernel experiments | `large` | Disposable KVM guest only |
| `ml_gpu` | GPU inference or training smoke tests | `gpu_small` | GPU-equipped host or cloud GPU SKU (override to `gpu_large` if needed) |
| `control_plane_svc` | Registry, Git mirror, `sccache`, module proxies | `medium` | `control_plane` role hosts (`proxmox_control_plane`) |

---

## 3. Capacity Catalog & Cloud SKU Equivalents

All 9 classes are defined in `config/devenv.yaml` (`spec.capacity`) and validated against [`capacity.schema.json`](../../spec/01-software-dev-environment/contracts/capacity.schema.json). Cloud SKUs are **guidance equivalents** (not mandatory dependencies) and may be overridden in `config/devenv.local.yaml`.

| Capacity ID | `vcpu_min` | `ram_gib_min` | `disk_gib_min` | `gpu` | AWS Examples | Azure Examples | GCP Examples |
|---|---:|---:|---:|:---:|---|---|---|
| `nano` | `0.25` | `0.5` | `4` | `false` | `t4g.nano`, `t3.nano` | `B1ls`, `B1s` | `e2-micro` |
| `micro` | `1` | `1` | `8` | `false` | `t4g.micro`, `t3.micro` | `B1ms`, `B2s` | `e2-small` |
| `small` | `2` | `4` | `20` | `false` | `t3.small`, `m7g.medium` | `B2ms`, `D2s_v5` | `e2-medium`, `n2-standard-2` |
| `medium` | `4` | `8` | `40` | `false` | `m7i.large`, `c7i.large` | `D4s_v5`, `F4s_v2` | `n2-standard-4` |
| `large` | `8` | `16` | `80` | `false` | `m7i.xlarge`, `c7i.xlarge` | `D8s_v5`, `F8s_v2` | `n2-standard-8` |
| `xlarge` | `16` | `32` | `160` | `false` | `m7i.2xlarge`, `r7i.xlarge` | `D16s_v5`, `E8s_v5` | `n2-standard-16`, `n2-highmem-8` |
| `2xlarge` | `32` | `64` | `320` | `false` | `m7i.4xlarge`, `c7i.4xlarge` | `D32s_v5` | `n2-standard-32` |
| `gpu_small` | `4` | `16` | `10`* | `true` | `g4dn.xlarge`, `g5.xlarge` | `NC4as_T4_v3` | `n1-standard-4` (+ T4) |
| `gpu_large` | `16` | `64` | `10`* | `true` | `g5.4xlarge`, `p3.2xlarge` | `NC16as_T4_v3` | `a2-highgpu-1g` |

*\*Schema default when `disk_gib_min` is not explicitly specified.*

---

## 4. Local Host Pools & Guest Sizing

Each `host_type` declares a `default_capacity_pool` representing the largest single workload class it is expected to serve under normal conditions:

| `host_type` | `default_capacity_pool` | Typical Sizing Mechanism |
|---|---|---|
| `apple_silicon_workstation` | `large` | Native process slice, Docker resource limits, or Parallels/Tart/QEMU VM vCPU & RAM args |
| `linux_x86_vm_farm` | `xlarge` | Carve vCPU/RAM pool from host (`VM_VCPUS` / `VM_RAM_MB` for `lin-devvm` / `win-devvm`, or container `--cpus`/`--memory`) |
| `linux_rolling_workstation` | `medium` | Native process or local container resource limits |
| `proxmox_control_plane` | `large` | Kubernetes Pod requests/limits or Proxmox VM template sizing |

In `config/devenv.local.yaml`, each concrete `HostRecord` sets its actual `ram_gib`, `cpu_threads`, and `capacity_pool`. If a host's remaining free RAM or vCPUs fall below a requested class (for example, `large` requires at least 16 GiB RAM and 8 vCPUs), the scheduler skips that host and falls back to another eligible host, cloud equivalent, or returns `dependency_fault` (`TC-CAP-02`).

---

## 5. Declaring Capacity in Pipelines & Targets

### Target Defaults

Targets in `config/devenv.yaml` may specify a `default_task_profile` (for example, `linux.amd64.docker` defaults to `unit_fast`, `linux.amd64.vm.ubuntu` defaults to `system_e2e`, `darwin.arm64.native` defaults to `compile_rust_large`, and `windows.amd64.vm` defaults to `compile_release_matrix`).

### Pipeline Stage Overrides

Individual stages in a `PipelineSpec` can declare a `task_profile` and optionally override the resolved `capacity_id` when a specific repository needs extra headroom:

```yaml
apiVersion: devenv/v1
kind: Pipeline
metadata:
  name: service-release
  repo: example-org/service
spec:
  matrix:
    - linux.amd64.docker
    - darwin.arm64.native
    - windows.amd64.vm
  stages:
    - name: lint
      type: lint
      task_profile: lint_smoke           # resolves to nano
      command: ruff check .

    - name: unit
      type: unit
      task_profile: unit_fast            # resolves to micro
      verify: scripts/verify.sh --quick

    - name: build-release
      type: build
      task_profile: compile_rust_large   # normally large
      capacity_id: xlarge                # explicit override for heavy workspace
      target: linux.amd64.vm.ubuntu

    - name: system-e2e
      type: system
      task_profile: system_e2e           # resolves to medium
      target: k8s.default
```

---

## 6. Scheduling Policy & Overriding Cloud SKUs

- **Smallest-fit rule (`TC-09`):** The scheduler always picks the smallest `CapacityProfile` that satisfies a `task_profile`. Do not bump `default_task_profile` globally just to fix one heavy job — use stage-level `capacity_id` overrides instead.
- **No mandatory cloud lock-in:** Cloud mappings are metadata until an operator explicitly enables a cloud burst provider.
- **Local SKU overrides:** Because cloud provider families evolve over time, you can override `spec.capacity.<class>.cloud` lists inside `config/devenv.local.yaml` without editing the committed catalog.
