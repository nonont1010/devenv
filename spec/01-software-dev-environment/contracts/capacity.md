# Contract: Capacity scheduling

Work requests declare a **task profile**. The scheduler maps profile → `CapacityProfile` → a concrete **placement** (local host slice, guest VM size, container limits, or cloud instance type).

## Task profiles → capacity

| Task profile | Typical work | Capacity id | Placement notes |
|---|---|---|---|
| `lint_smoke` | ruff, fmt, `--help`, unit &lt;1s | `nano` | local process or tiny container |
| `unit_fast` | pytest/cargo unit | `micro` | small container / 1 vCPU VM |
| `integration` | multi-component tests | `small` | small VM or 2 vCPU container |
| `system_e2e` | full verify, browser QA | `medium` | dedicated guest |
| `compile_rust_large` | large Rust/C++ workspace, SMT | `large` / `xlarge` | vm_farm host; high RAM |
| `compile_release_matrix` | multi-target release | `xlarge` | fan-out across hosts by arch |
| `kernel_isolated` | ptrace/KVM nested | `large` | disposable KVM only |
| `ml_gpu` | GPU inference/train smoke | `gpu_small` / `gpu_large` | GPU host or cloud GPU SKU |
| `control_plane_svc` | registry, git, caches | `medium` | control_plane role hosts |

## Scheduler algorithm (normative)

```
place(request):
  capacity = CAPACITY[request.task_profile]   # or explicit capacity_id
  candidates = hosts where:
    host meets capacity.vcpu_min/ram_gib_min (remaining free)
    host.roles ∩ request.required_roles ≠ ∅
    host.arch in request.arches (if set)
    host.capabilities cover request.orchestrator/guest
  prefer: local already-warm guests → same-arch local → cloud map[capacity]
  if none: error code dependency_fault (retryable if cloud enabled)
```

## Cloud instance size mapping (guidance catalog)

Exact SKUs drift; treat as **equivalents**, override in local config.

| Capacity | AWS (examples) | Azure (examples) | GCP (examples) |
|---|---|---|---|
| `nano` | `t4g.nano`, `t3.nano` | `B1ls`, `B1s` | `e2-micro` |
| `micro` | `t4g.micro`, `t3.micro` | `B1ms`, `B2s` | `e2-small` |
| `small` | `t3.small`, `m7g.medium` | `B2ms`, `D2s_v5` | `e2-medium`, `n2-standard-2` |
| `medium` | `m7i.large`, `c7i.large` | `D4s_v5`, `F4s_v2` | `n2-standard-4` |
| `large` | `m7i.xlarge`, `c7i.xlarge` | `D8s_v5`, `F8s_v2` | `n2-standard-8` |
| `xlarge` | `m7i.2xlarge`, `r7i.xlarge` | `D16s_v5`, `E8s_v5` | `n2-standard-16`, `n2-highmem-8` |
| `2xlarge` | `m7i.4xlarge`, `c7i.4xlarge` | `D32s_v5` | `n2-standard-32` |
| `gpu_small` | `g4dn.xlarge`, `g5.xlarge` | `NC4as_T4_v3` | `n1-standard-4` + T4 |
| `gpu_large` | `g5.4xlarge`, `p3.2xlarge` | `NC16as_T4_v3` | `a2-highgpu-1g` |

Local lab: capacity is satisfied by **reserving** vCPU/RAM from a host’s pool (e.g. carve `large` from `linux_x86_vm_farm`) or by sizing a guest (`VM_VCPUS` / `VM_RAM_MB`).

## Pipeline stage field

```yaml
stages:
  - name: unit
    type: unit
    task_profile: unit_fast      # → micro
  - name: build-release
    type: build
    task_profile: compile_rust_large  # → large/xlarge on vm_farm
    capacity_id: xlarge          # optional explicit override
```
