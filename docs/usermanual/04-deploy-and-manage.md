# 4. Deploy and Manage

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](03-hosts-targets-capacity.md) · [Next →](05-provisioning.md)

## Table of Contents

- [What works today](#what-works-today)
- [Deploy](#deploy)
- [Deploy a container with docker](#deploy-a-container-with-docker)
- [Deploy a VM with libvirt](#deploy-a-vm-with-libvirt)
- [Deploy to Kubernetes](#deploy-to-kubernetes)
- [Deploy a VM with parallels or qemu_bsd](#deploy-a-vm-with-parallels-or-qemu_bsd)
- [Deploy a VM with tart](#deploy-a-vm-with-tart)
- [Record a VM with the proxmox scaffold](#record-a-vm-with-the-proxmox-scaffold)
- [Run a cvm task or an iacforge stack](#run-a-cvm-task-or-an-iacforge-stack)
- [Handles](#handles)
- [Status and destroy](#status-and-destroy)
- [Artifacts](#artifacts)
- [Drivers and maturity](#drivers-and-maturity)
- [Safety properties](#safety-properties)
- [Not available yet](#not-available-yet)

## What works today

| Command | Status |
|---|---|
| `devenv deploy` | **Built** — all ten orchestrators (all but `local_fs` drive the local host only; `proxmox` is a state-only scaffold) |
| `devenv manage status` | **Built** — all orchestrators |
| `devenv manage destroy` | **Built** — all orchestrators, idempotent |
| a local-only orchestrator on an OS its driver does not support (e.g. `parallels` on Linux) | `unsupported_platform`, exit `6`, dry-run included |
| `manage logs`, `manage exec` | **Not in CLI** (drivers implement them; dispatch does not expose them) |

All ten orchestrators are routed. All but `local_fs` drive the local host only, each on the OSes its driver supports; `proxmox` records state and creates no VM.

## Deploy

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"
echo hello > /tmp/devenv-demo.txt
W=$(mktemp -d)

$D deploy --target local.fs --artifact /tmp/devenv-demo.txt --dry-run --workdir "$W"
```
```text
handle id=<workdir>/local_fs/local.fs
dry_run=true
```

Dry run records nothing. Real deploy, with the envelope:

```bash
$D --json deploy --target local.fs --artifact /tmp/devenv-demo.txt --workdir "$W" | tee /tmp/deploy.json
```
```json
{ "ok": true, "command": "deploy", "host": "local", "exit_code": 0,
  "data": {
    "handle": { "orchestrator": "local_fs", "target_id": "local.fs", "host_id": "local",
                "id": "<workdir>/local_fs/local.fs", "created_at": "2026-…Z" },
    "endpoints": { "path": "<workdir>/local_fs/local.fs/payload/devenv-demo.txt" },
    "warnings": [], "dry_run": false } }
```

| Option | Meaning |
|---|---|
| `--target ID` (required) | Target id recorded in the handle (for `local_fs` any safe id works; use real ids from `targets list`) |
| `--artifact URI_OR_PATH` (required) | Local path or `file://` URI for files |
| `--kind` (default `file`), `--name`, `--version` (default `0`), `--digest` | Artifact metadata; `sha256` digest is computed for local files |
| `--orchestrator` (default `local_fs`) | Any of the ten; an unknown name returns `unknown_orchestrator` |
| `--config-json JSON` | JSON object of driver settings for `libvirt`, `kubernetes`, `parallels`, `qemu_bsd`, `tart`, `proxmox`, `cvm`, or `iacforge` (MCP: `config`); see [Deploy a VM with libvirt](#deploy-a-vm-with-libvirt), [Deploy to Kubernetes](#deploy-to-kubernetes), [Deploy a VM with parallels or qemu_bsd](#deploy-a-vm-with-parallels-or-qemu_bsd), [Deploy a VM with tart](#deploy-a-vm-with-tart), [Record a VM with the proxmox scaffold](#record-a-vm-with-the-proxmox-scaffold), and [Run a cvm task or an iacforge stack](#run-a-cvm-task-or-an-iacforge-stack) |
| `--host ID` | Recorded in the handle (default `local`) |
| `--dest REL_PATH` | Destination under the payload directory (path-confined) |
| `--workdir DIR` | Where state lives; default is the stable `<repo>/target/devenv` |
| `--dry-run` | Plan only |

If you pass `--workdir`, use the same value for later `manage` calls.

## Deploy a container with docker

`--orchestrator docker` drives the local `docker` CLI only. `--host` must be `local` (or `localhost`); any other value returns `invalid_input` with path `host_id`. The artifact must be kind `oci_image` (an `oci://…` URI or `name:version`) with an explicit `--digest`. Ports are `CONTAINER:HOST` and always bind to `127.0.0.1`; `--restart` takes `no`, `on-failure`, `unless-stopped`, or `always`. A daemon that is down returns `dependency_fault` (retryable); a missing `docker` CLI returns `missing_tool`. `--dry-run` prints the planned `docker run` command in warnings and never runs docker.

```bash
$D deploy --target web --orchestrator docker --kind oci_image --artifact oci://registry.example/app:1.0 --name app --version 1.0 --digest sha256:<64 hex> --port 8080:18080 --env MODE=dev --dry-run
```

## Deploy a VM with libvirt

`--orchestrator libvirt` is a facade over the sibling `lin-devvm` / `win-devvm` scripts and runs on the local host only. `--host` must be `local` (or `localhost`); any other value returns `invalid_input` with path `host_id`. The script root comes from `DEVENV_LIN_DEVVM_ROOT` (Linux guests) or `DEVENV_WIN_DEVVM_ROOT` (guests starting with `win`, or guest driver `windows`); if the variable is unset, the command returns `missing_tool`.

VM settings go in `--config-json '<JSON object>'` (MCP: `config`). `vm_name` is required and must match `^[a-z][a-z0-9-]{0,62}$`. Optional keys, with defaults: `guest` (`ubuntu`), `role` (`dev`), `ram_mb` (`8192`), `vcpus` (`4`), `disk_gb` (`40`), `force` (bool), and `guest_driver`. Unknown keys return `invalid_input`. The artifact kind is `file`, `vm_image`, or `oci_image`, and `--digest` must be `sha256:<64 hex>`.

State lives in `<workdir>/libvirt/<target_id>/`: a `state.json` marker and `events.log`, with VM files under `vm/`. Without `--workdir`, libvirt uses the stable default `<repo>/target/devenv`, so redeploying the same config is a no-op and a changed config reprovisions. Pass the same `--workdir` to `manage status` and `manage destroy`. A handle whose id is outside `<workdir>/libvirt/` is refused with `invalid_input` on `handle.id`. A provision failure returns `dependency_fault` with the script's stderr. Health in `manage status` comes from the state marker. `--dry-run` never runs the scripts.

```bash
export DEVENV_LIN_DEVVM_ROOT=/path/to/lin-devvm
$D deploy --target linux.dev --orchestrator libvirt --kind vm_image --artifact https://images.example/ubuntu-base.qcow2 --name ubuntu-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "dev1", "guest": "ubuntu", "ram_mb": 8192}' --dry-run
```

## Deploy to Kubernetes

`--orchestrator kubernetes` runs the local `kubectl`. `--host` names the machine running `kubectl`, so it must be `local` (or `localhost`); any other value returns `invalid_input` with path `host_id`. The cluster is chosen by `config.context` (a kubeconfig context name, passed as `kubectl --context=`); without it, `kubectl` uses the kubeconfig's current context. The kubeconfig path comes only from `DEVENV_KUBECONFIG` (otherwise `kubectl`'s own default). A missing `kubectl` returns `missing_tool`.

Settings go in `--config-json` (MCP: `config`): `namespace` (default `default`), `name` (default the target id; both DNS-1123 labels), `replicas` (default `1`), `image` (defaults to the `oci_image` artifact), `manifest` (path relative to the workdir; uses `kubectl apply` instead of `create deployment`), and `context`. Unknown keys return `invalid_input`.

State lives in `<workdir>/kubernetes/<target_id>/` (`state.json` marker, including the context, and `events.log`). Without `--workdir`, the stable default `<repo>/target/devenv` is used, so redeploying the same config is a no-op and a changed config replaces the deployment. `manage status` reports the recorded state (no live cluster check); `manage destroy` deletes the deployment in the recorded context. A handle whose id is outside `<workdir>/kubernetes/` is refused with `invalid_input` on `handle.id`. A failed `kubectl` call returns `dependency_fault` with its stderr. `--dry-run` prints the planned `kubectl` command and never runs it.

```bash
$D deploy --target web.dev --orchestrator kubernetes --kind oci_image --artifact oci://registry.example/app:1.0 --name app --version 1.0 --digest sha256:<64 hex> --config-json '{"namespace": "dev", "name": "web", "context": "kind-lab"}' --dry-run
```

## Deploy a VM with parallels or qemu_bsd

`--orchestrator parallels` and `--orchestrator qemu_bsd` are facades over the sibling `win-devvm` scripts, built on the same code as `libvirt`. They differ in what they tell the scripts and where they run:

| Orchestrator | Runs on | Default `guest` | Passed to the scripts |
|---|---|---|---|
| `parallels` | macOS only | `windows11` | `HYPERVISOR=parallels` |
| `qemu_bsd` | Linux or macOS | `freebsd` | `HYPERVISOR=libvirt` and `GUEST` (`freebsd`; `openbsd` only once the scripts support it) |

Both run on the local host only: `--host` must be `local` (or `localhost`); any other value returns `invalid_input` with path `host_id`. On an operating system the driver does not support, `deploy`, `manage status`, and `manage destroy` return `unsupported_platform` (exit `6`) before anything runs, `--dry-run` included. The script root always comes from `DEVENV_WIN_DEVVM_ROOT`; if it is unset, the command returns `missing_tool`.

Settings, artifact rules, and state work exactly as for [libvirt](#deploy-a-vm-with-libvirt): `--config-json` takes the same keys (`vm_name` required), state lives in `<workdir>/parallels/<target_id>/` or `<workdir>/qemu_bsd/<target_id>/`, the default workdir is the stable `<repo>/target/devenv`, redeploying the same config is a no-op, and a handle whose id is outside that orchestrator's state directory is refused with `invalid_input` on `handle.id`.

```bash
export DEVENV_WIN_DEVVM_ROOT=/path/to/win-devvm
$D deploy --target freebsd.dev --orchestrator qemu_bsd --kind vm_image --artifact https://images.example/freebsd-base.qcow2 --name freebsd-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "bsd1", "ram_mb": 2048}' --dry-run
```
```text
handle id=<repo>/target/devenv/qemu_bsd/freebsd.dev
dry_run=true
```

The same command with `--orchestrator parallels` on a Linux machine:

```text
error [unsupported_platform]: orchestrator 'parallels' runs on darwin only; this machine is linux
```

These two paths are tested with a fake runner only; they have not been run against a real `win-devvm` checkout from this repo.

## Deploy a VM with tart

`--orchestrator tart` clones a macOS VM with the `tart` CLI (local macOS host only; other systems get `unsupported_platform`). `--config-json` takes `vm_name` (required), `image`, `ram_mb`, `vcpus`, and `force`. Without `image`, an `oci://` artifact URI is used, otherwise `<name>:<version>`.

```bash
$D deploy --target darwin.dev --orchestrator tart --kind vm_image --artifact oci://registry.example/macos-base:1.0.0 --name macos-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"vm_name": "mac1", "ram_mb": 8192}' --dry-run
```

- Deploy clones and configures the VM but does **not** start it, so `manage status` reports `stopped` until you run `tart run`. It reads `tart list`: a missing VM is `failed`, and `unknown` means `tart` could not be asked.
- Changing the config stops and deletes the old VM before cloning.
- `force: true` deletes an existing VM named `vm_name` before the first clone.
- State lives in `<workdir>/tart/<target_id>/`; the default workdir is `<repo>/target/devenv`.

## Record a VM with the proxmox scaffold

`--orchestrator proxmox` is a **scaffold**: it records the desired VM and never calls `pvesh`, so no VM is created. It accepts the local host on Linux only (other systems get `unsupported_platform`). `--config-json` takes `vmid`, `node`, `cores`, and `memory_mb`, all optional.

```bash
$D deploy --target linux.dev --orchestrator proxmox --kind vm_image --artifact https://images.example/linux-base.qcow2 --name linux-base --version 1.0.0 --digest sha256:<64 hex> --config-json '{"cores": 2, "memory_mb": 2048}' --dry-run
```

- `manage status` reports `unknown` and not healthy while a record exists, and `stopped` after `manage destroy`.
- State lives in `<workdir>/proxmox/<target_id>/`; the default workdir is `<repo>/target/devenv`.

## Run a cvm task or an iacforge stack

Both are passthroughs to a CLI on the local host. The binary comes from `DEVENV_CVM_ROOT` / `DEVENV_IACFORGE_ROOT`, else `PATH`.

```bash
$D deploy --target agent.task --orchestrator cvm --kind task --artifact task://smoke --name "run the tests" --version 1 --digest sha256:<64 hex> --config-json '{"backend": "docker", "budget": "1.00"}' --dry-run
$D deploy --target infra.dev --orchestrator iacforge --artifact ./stack.yaml --config-json '{"stack": "/abs/path/stack.yaml"}' --dry-run
```

- **cvm** runs `cvm [OPTIONS] -- <task>` and waits for it to finish (up to 30 minutes). An agent task costs money, and `dir` copies that directory (relative to where `devenv` runs) into the sandbox. `manage status` reports `stopped` and healthy: the task has completed. `manage destroy` removes only devenv's record, so a workspace kept with `keep` stays.
- **iacforge** runs `apply` in the stack file's directory, and `destroy` with the same engine. Use an absolute `stack` path; a relative one resolves under the state directory. The provider is set in the stack file. Changing the stack path or engine is refused until you destroy the old deployment. A failed `destroy` keeps the record unless `--force`. `manage status` reports `unknown`: live resources are not checked.
- Over `devenv-lan` with auth on, deploy and destroy return `authz` unless the server sets `DEVENV_LAB_ALLOW_WRITE=1`; `cvm` and `iacforge` also need `DEVENV_LAB_ALLOW_SPEND=1` (their dry runs need only the first).

## Handles

A **handle** is the 5-field record that identifies a deployment: `orchestrator`, `target_id`, `host_id`, `id`, `created_at`. `manage` needs it back. Pass it as one JSON object:

```bash
H=$(jq -c .data.handle /tmp/deploy.json)
$D manage status --handle-json "$H"
```

or as discrete flags (all five required together):

```bash
$D manage status --orchestrator local_fs --target-id local.fs --host-id local \
   --id "<id from deploy>" --created-at "<created_at from deploy>"
```

## Status and destroy

```bash
$D manage status  --handle-json "$H"   # handle id=... phase=running healthy=True
$D manage destroy --handle-json "$H"   # destroyed handle id=...
$D manage destroy --handle-json "$H"   # idempotent: same result, exit 0
$D manage status  --handle-json "$H"   # phase=stopped healthy=False
$D manage destroy --handle-json "$H" --force
```

For every orchestrator except `local_fs` and `docker`, pass `--workdir DIR` to `manage status` and `manage destroy` with the same value used at deploy time.

`destroy` refuses forged handles and directories without the driver's state marker (path confinement; see `tests/security/test_path_confine.py`).

## Artifacts

For `file` artifacts (the default `--kind`) the CLI hashes the file for you and requires it to exist locally; a missing file or an `oci://…` URI with the default kind exits `2`. For other kinds (`--kind oci`, …) you must pass `--digest sha256:…`. Local FS registry publish/pull is built ([registry](../user/registry.md)); remote OCI fetch via `deploy` is still planned — non-file artifacts remain metadata-only for deploy today.

## Drivers and maturity

```bash
$D --json orchestrators list | jq -r '.data.orchestrators[] | [.name,.maturity] | @tsv'
$D --json guests list | jq -r '.data.guests[] | [.name,.maturity] | @tsv'
```

| Orchestrator | Maturity | Substrate |
|---|---|---|
| `local_fs` | stable | jailed copy (dispatchable) |
| `docker` | beta | `docker` CLI (dispatchable; local daemon only) |
| `libvirt` | beta | `lin-devvm` / `win-devvm` (dispatchable; local host only) |
| `kubernetes` | beta | `kubectl` (dispatchable; local `kubectl`, cluster via `config.context`) |
| `parallels` | beta | `win-devvm` with `HYPERVISOR=parallels` (dispatchable; local macOS host only) |
| `qemu_bsd` | beta | `win-devvm` with `GUEST=freebsd` (dispatchable; local host only) |
| `tart` | beta | `tart` CLI (dispatchable; local macOS host only) |
| `cvm` | beta | `cvm` CLI (dispatchable; local Linux or macOS host) |
| `iacforge` | beta | `iacforge` CLI (dispatchable; local host only) |
| `proxmox` | scaffold | state-only (dispatchable; local Linux host only) |

| Guest | Maturity |
|---|---|
| `linux_libvirt`, `windows_libvirt`, `windows_parallels` | stable |
| `freebsd_qemu`, `macos_tart` | beta |
| `openbsd_qemu`, `linux_proxmox` | scaffold |

"Stable"/"beta" describe the driver contract implementation as tested offline with injected runners — not proven live-lab reliability. Check each target's orchestrator (`targets show`) and `doctor` before relying on it.

## Safety properties

- Writes are jailed under the workdir; `..`, absolute destinations, and symlink escapes are rejected (`invalid_input`).
- Destroy is idempotent and only removes directories the driver itself marked.
- `dry_run` never touches a runner or the filesystem for drivers that implement it.
- Literal `token`/`password` arguments are rejected; pass env var names ([chapter 2](02-configuration-and-secrets.md#secrets-by-name)).

## What `manage status` checks

`running` means the backend confirmed it just now. `libvirt`, `parallels` and `qemu_bsd` read the hypervisor state from `vm.sh status`; `kubernetes` reads ready replicas with `kubectl get deployment`; `tart` reads `tart list`; `docker` inspects the container; `local_fs` re-hashes the payload. When the backend cannot be asked, the phase is `unknown` and not healthy.

## Not available yet

`devenv build`, `devenv test`, `manage logs|exec`. Local FS registry: [registry](../user/registry.md). Pipeline runner: [pipelines](../user/pipelines.md). Remote Nexus/OCI planned.
