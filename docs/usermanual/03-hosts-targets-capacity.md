# 3. Hosts, Targets, and Capacity

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](02-configuration-and-secrets.md) · [Next →](04-deploy-and-manage.md)

## Table of Contents

- [Concepts](#concepts)
- [Hosts](#hosts)
- [Checking tools: probe and doctor](#checking-tools-probe-and-doctor)
- [Targets](#targets)
- [Capacity classes](#capacity-classes)
- [Placement](#placement)
- [Reference](#reference)

## Concepts

| Term | Meaning | Where defined |
|---|---|---|
| **host_type** | Abstract class of machine (OS, arch, roles, capabilities) | `config/devenv.yaml` |
| **host** | A concrete machine bound to a `host_type` | `config/devenv.local.yaml` (gitignored) |
| **target** | Something you can deploy to: id, kind, OS/arch, orchestrator, optional guest driver, `preferred_host_types` | `config/devenv.yaml` |
| **capacity class** | Resource size (`nano` … `2xlarge`, `gpu_*`) with cloud-SKU guidance | `config/devenv.yaml` |
| **task profile** | Named workload → capacity class (`unit_fast` → `micro`) | `config/devenv.yaml` |

Targets name host *types*, never hostnames; that is how the same target works on whichever of your machines match.

## Hosts

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"
$D hosts list
$D --json hosts list | jq '.data.hosts[] | {id, host_type, arch, capacity_pool}'
```

The four baseline host types:

| `host_type` | OS / arch | Roles | Typical use |
|---|---|---|---|
| `apple_silicon_workstation` | macOS arm64 | `workstation`, `apple_ci` | Native macOS builds, Tart / Parallels guests, arm64 Docker |
| `linux_x86_vm_farm` | Linux amd64 | `vm_farm`, `cache` | libvirt Linux/Windows/BSD guests, Docker/Podman |
| `linux_rolling_workstation` | Linux amd64 (override for arm64) | `workstation`, `rolling_linux` | Rolling-distro validation, containers |
| `proxmox_control_plane` | Proxmox amd64 | `control_plane`, `registry`, `k8s_control`, `cache` | Kubernetes control, registry, caches |

You only configure the types you own.

## Checking tools: probe and doctor

```bash
$D doctor                              # every host
$D hosts probe --host linux-farm-01    # one host
$D hosts probe --all
$D hosts doctor --host proxmox-01
```
```text
doctor: degraded
  apple-ws-01: missing_tools=VBoxManage,cvm,iacforge,prlctl,tart
  linux-farm-01: missing_tools=cvm,iacforge
```

How it works: each host's declared `capabilities` (hypervisors, container engines, orchestrators) map to expected executables (`docker`, `podman`, `kubectl`, `virsh`, `prlctl`, `tart`, `qemu-img`, `VBoxManage`, `cvm`, `iacforge`, …). The check is `shutil.which` on **the machine running `devenv`**. For hosts whose `reach.ssh` is not `local`, the envelope carries the warning `PATH checked on the invoking machine; remote probing is not performed`. Treat results for remote hosts as informational until remote probing exists (**not built**).

`hosts probe` requires exactly one of `--host ID` / `--all`. `doctor` always exits `0`; read `data.ok` (`--json`) or the `doctor: ok|degraded` line.

## Targets

```bash
$D targets list
$D targets show linux.amd64.docker
```
```text
linux.amd64.docker
```
```json
{ "id": "linux.amd64.docker", "kind": "container", "os": "linux", "arch": "amd64",
  "orchestrator": "docker", "preferred_host_types": ["linux_x86_vm_farm"],
  "default_task_profile": "unit_fast" }
```

The 14 seed targets:

| Group | Ids |
|---|---|
| Filesystem | `local.fs`, `darwin.arm64.native` |
| Containers | `linux.amd64.docker`, `linux.arm64.docker` |
| Linux VMs | `linux.amd64.vm.ubuntu`, `linux.amd64.vm.omarchy` |
| Windows VMs | `windows.amd64.vm`, `windows.arm64.vm` |
| macOS VM | `darwin.arm64.tart` |
| BSD VMs | `freebsd.arm64.vm`, `freebsd.amd64.vm`, `openbsd.arm64.vm`, `openbsd.amd64.vm` |
| Kubernetes | `k8s.default` |

`targets list` only shows what is *defined*. Whether a target is *deployable* via `deploy` today depends on its orchestrator: only `local_fs`, `docker` (local daemon), `libvirt` (local host), `kubernetes` (local `kubectl`), `parallels` (local macOS host), `qemu_bsd` (local host), `tart` (local macOS host), and `proxmox` (local Linux host; state-only scaffold) ([chapter 4](04-deploy-and-manage.md)).

## Capacity classes

Sizes (vCPU / RAM GiB minimum) from `config/devenv.yaml`:

| Class | vCPU | RAM | Example task profile |
|---|---|---|---|
| `nano` | 0.25 | 0.5 | `lint_smoke` |
| `micro` | 1 | 1 | `unit_fast` |
| `small` | 2 | 4 | `integration` |
| `medium` | 4 | 8 | `system_e2e`, `control_plane_svc` |
| `large` | 8 | 16 | `compile_rust_large`, `kernel_isolated` |
| `xlarge` | 16 | 32 | `compile_release_matrix` |
| `2xlarge` | 32 | 64 | — |
| `gpu_small` / `gpu_large` | 4 / 16 | 16 / 64 | `ml_gpu` (small) |

Each class lists AWS/Azure/GCP instance families as **guidance only** (no cloud dependency).

## Placement

![capacity placement](../assets/examples/capacity-placement.svg)

The scheduler picks the **smallest host that fits** the class (by free vCPU/RAM, required roles, and arch), else cloud SKU guidance if enabled, else `dependency_fault`. Current status: **a Python API (`devenv.core.capacity.place`), not a CLI/MCP command.**

```bash
uv run python - <<'PY'
from pathlib import Path
from devenv.core.config import load_config
from devenv.core.hosts import build_hosts
from devenv.core.capacity import place

cfg = load_config(Path("."), local_path=Path("tests/fixtures/lab.local.yaml"))
print(place("unit_fast", build_hosts(cfg).list(), cfg).to_dict())
PY
```

Output includes `capacity_id` (`micro`), `host_id`, the `reservation`, and `reasons` for skipped hosts. Hosts without `ram_gib`/`cpu_threads` fall back to their `capacity_pool` minimums.

## Reference

- [`docs/user/capacity-and-scheduling.md`](../user/capacity-and-scheduling.md) — full class and SKU tables
- [`contracts/capacity.md`](../../spec/01-software-dev-environment/contracts/capacity.md)
- [Architecture → capacity](../architecture.md#capacity-placement)
