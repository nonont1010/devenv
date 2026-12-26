# Operator Quickstart

> **Status note:** This page describes the target workflow. Built today: `hosts`, `targets`, `orchestrators`, `guests`, `doctor`, `deploy` and `manage status|destroy` (`local_fs`, `docker` (local daemon only), `libvirt` (local host only), `kubernetes` (local `kubectl`), `parallels` (local macOS host only), `qemu_bsd` (local host only), `tart` (local macOS host only), and `proxmox` (local Linux host; state-only scaffold)), `provision host`, `pipeline run|status`, and local FS `registry publish|pull`. `devenv build`, `devenv test`, `manage logs|exec`, and remote Nexus/OCI registry are **planned**. For verified commands see the [user manual](../usermanual/README.md) and [How-to](../how-to.md); [Purpose → maturity](../purpose.md#maturity-at-a-glance) is authoritative.

This guide walks through bringing up `devenv` on a local lab using abstract **`host_types`**. Concrete hostnames, SSH aliases, and checkout paths live only in your local gitignored `config/devenv.local.yaml`.

```mermaid
flowchart LR
    S1["1. Map host_types<br/>config/devenv.local.yaml"] --> S2["2. Export env vars<br/>.env or shell"]
    S2 --> S3["3. Verify SSH & probe<br/>devenv hosts probe --all"]
    S3 --> S4["4. Run doctor<br/>devenv doctor"]
    S4 --> S5["5. Deploy<br/>devenv deploy (local_fs)"]
    S5 --> S6["6. Day-2 Manage<br/>devenv manage status / destroy"]
```

---

## 1. Understand the Abstract `host_types`

`config/devenv.yaml` ships four standard `host_types`. You do not need all four to start — configure whichever host types you operate:

| `host_type` | OS / Arch | Primary Roles | Typical Workloads |
|---|---|---|---|
| `apple_silicon_workstation` | macOS (`arm64`) | `workstation`, `apple_ci` | Native macOS builds, Tart macOS VMs, Parallels Windows arm64, Docker arm64, BSD arm64 VMs |
| `linux_x86_vm_farm` | Linux (`amd64`) | `vm_farm`, `cache` | Linux & Windows amd64 libvirt VMs, Docker/Podman amd64, BSD amd64 VMs, local CI |
| `linux_rolling_workstation` | Linux (`amd64` or `arm64`) | `workstation`, `rolling_linux` | Rolling Linux native validation, Docker/Podman containers, lightweight CI |
| `proxmox_control_plane` | Proxmox (`amd64`) | `control_plane`, `registry`, `k8s_control`, `cache` | Kubernetes (`k8s.default`), OCI/artifact registry, build caches, persistent VMs |

---

## 2. Create Your Local Inventory Overlay

Copy `config/devenv.local.yaml.example` → `config/devenv.local.yaml` (gitignored — never force-add) and edit to bind your concrete machines to `host_types`. Full checklist: [bootstrap](bootstrap.md). Example shape:

```yaml
apiVersion: devenv/v1
kind: LabConfig
metadata:
  name: local-lab

spec:
  hosts:
    - id: linux-farm-01
      host_type: linux_x86_vm_farm
      os_family: linux
      arch: amd64
      ram_gib: 128
      cpu_threads: 32
      capacity_pool: xlarge
      roles: [vm_farm, cache]
      reach:
        ssh: local
      capabilities:
        hypervisors: [libvirt, qemu]
        container_engines: [docker, podman]
        orchestrators: [local_fs, docker, libvirt, qemu_bsd, cvm, iacforge, kubernetes]

    - id: apple-ws-01
      host_type: apple_silicon_workstation
      os_family: macos
      arch: arm64
      ram_gib: 64
      cpu_threads: 14
      capacity_pool: large
      roles: [workstation, apple_ci]
      reach:
        ssh: operator@apple-ws-01.example.invalid
      capabilities:
        hypervisors: [parallels, tart, qemu]
        container_engines: [docker]
        orchestrators: [local_fs, docker, parallels, tart, qemu_bsd, cvm, iacforge]

    - id: linux-rolling-01
      host_type: linux_rolling_workstation
      os_family: linux
      arch: amd64
      ram_gib: 32
      cpu_threads: 16
      capacity_pool: medium
      roles: [workstation, rolling_linux]
      reach:
        ssh: operator@linux-rolling-01.example.invalid
      capabilities:
        hypervisors: [qemu]
        container_engines: [docker, podman]
        orchestrators: [local_fs, docker, cvm, iacforge]

    - id: proxmox-01
      host_type: proxmox_control_plane
      os_family: proxmox
      arch: amd64
      ram_gib: 64
      cpu_threads: 16
      capacity_pool: large
      roles: [control_plane, registry, k8s_control, cache]
      reach:
        ssh: proxmox-01
      capabilities:
        hypervisors: [proxmox]
        container_engines: [docker]
        orchestrators: [proxmox, kubernetes, local_fs, iacforge, docker]
```

> **Note:** Use your own `~/.ssh/config` aliases or local hostnames inside `config/devenv.local.yaml`. Never commit concrete hostnames or IP addresses into `config/devenv.yaml` or `docs/`.

---

## 3. Configure Runtime Environment Variables

Secrets and local tooling roots are provided strictly via the process environment. Copy `.env.example` to `.env` (gitignored) or export variables in your shell:

```bash
cp .env.example .env
# Edit .env with your local values (never commit .env)
```

Key environment variable names referenced by `config/devenv.yaml`:

- **Credentials:** `GITHUB_TOKEN` (or `GH_TOKEN`), `DEVENV_REGISTRY_TOKEN`, `DEVENV_SSH_KEY_PATH`, `DEVENV_KUBECONFIG`, `DEVENV_SIGNING_IDENTITY`
- **Tooling roots:** `DEVENV_CVM_ROOT`, `DEVENV_LIN_DEVVM_ROOT`, `DEVENV_WIN_DEVVM_ROOT`, `DEVENV_GHA_VM_RUNNERS_ROOT`, `DEVENV_BUILD_TOOLING_ROOT`, `DEVENV_IACFORGE_ROOT`, `DEVENV_MGTLS_ROOT`

See [Configuration & Secrets](configuration.md) for the complete reference and validation rules.

---

## 4. Establish SSH Trust & Probe Hosts

Verify key-based SSH reachability from your primary control host to each remote inventory entry in `config/devenv.local.yaml`:

```bash
# Example: install your public key on a remote workstation if not yet trusted
ssh-copy-id -i ~/.ssh/id_ed25519.pub operator@linux-rolling-01.example.invalid
ssh operator@linux-rolling-01.example.invalid 'uname -a'
```

Then inspect and probe your inventory through `devenv`:

```bash
# List merged host inventory
devenv hosts list

# Check expected tools on PATH for every host (remote probing is not performed)
devenv hosts probe --all

# Run aggregate readiness checks (reports typed missing_tool entries if anything is absent)
devenv doctor
```

Add `--json` to any command to receive the schema-validated `DevenvCommandEnvelope`:

```bash
devenv doctor --json
```

---

## 5. Run Your First Deploy

### Inspect Available Targets

```bash
devenv targets list
devenv targets show linux.amd64.docker
```

### Deploy and Manage (Dry-Run First)

Only the `local_fs`, `docker` (local daemon), `libvirt` (local host), `kubernetes` (local `kubectl`), `parallels` (local macOS host), `qemu_bsd` (local host), `tart` (local macOS host), and `proxmox` (local Linux host; state-only scaffold) orchestrators are dispatchable today. (`devenv build` and `devenv test` are planned and not in the CLI.)

```bash
echo hello > /tmp/devenv-demo.txt

# Preview without writing anything
devenv deploy --target local.fs --artifact /tmp/devenv-demo.txt --dry-run

# Deploy, keep the handle, inspect, and tear down idempotently
devenv --json deploy --target local.fs --artifact /tmp/devenv-demo.txt --workdir /tmp/devenv-work > /tmp/deploy.json
H=$(jq -c .data.handle /tmp/deploy.json)
devenv manage status  --handle-json "$H"
devenv manage destroy --handle-json "$H"
```

### Provision a Linux Host Toolchain

```bash
devenv provision host --host linux-rolling-01 --dry-run
```

---

## 6. Using `devenv` From AI Agents (MCP)

Every dispatch command has a 1:1 MCP tool counterpart (`devenv_hosts_list`, `devenv_targets_list`, `devenv_deploy`, `devenv_manage_status`, `devenv_doctor`, `devenv_provision_host`, `devenv_pipeline_run`, etc. — 14 tools) returning the exact same `DevenvCommandEnvelope` payload and exit code.

- Credentials are inherited from the process environment — never passed as literal `--token` arguments (literals are rejected with `authz`).
- Interactive desktop-only operations (such as launching a local Parallels GUI viewer on an `apple_silicon_workstation`) remain CLI-only.

---

## 7. Terminal UI (`devenv-tui`)

Interactive control plane in the terminal (Textual). Same `dispatch(Command) -> Envelope` as CLI/MCP:

```bash
devenv-tui
```

Browse hosts, targets, orchestrators/guests, and doctor results in tables. Parity is contract-tested for CLI/MCP/HTTP; TUI relies on unit smoke tests because of interactive I/O.

---

## 8. Local HTTP API and Web UI (`devenv-serve`)

Serve the envelope API and static Web UI on loopback only:

```bash
devenv-serve
# default: http://127.0.0.1:8787 (API /api/*; static UI from web/dist if built)
```

The Web stack is Vite/React/TypeScript with shadcn/ui chrome and lumagrid for topology/visualization views. Do not expose `devenv-serve` beyond the local machine without an explicit reverse-proxy and auth layer.

---

## 9. Verify `devenv` Itself

Run `devenv`'s own verification gate before committing changes:

```bash
# Fast smoke + unit gate (works without config/devenv.local.yaml)
scripts/verify.sh --quick

# Full offline verification tiers
scripts/verify.sh --tier smoke,unit,integration,contract,security

# Live lab system matrix (opt-in): DEVENV_SYSTEM=1 scripts/verify.sh --tier system
```

## Next Steps

- [Configuration & Secrets](configuration.md) — Understand config merging, `.env.example`, and `secret_refs`.
- [Capacity & Scheduling](capacity-and-scheduling.md) — Tune `task_profile` placement and cloud SKU mappings.
- [Targets, Deploy & Manage](targets-and-deploy.md) — Explore the full 14-target seed matrix and day-2 operations.
