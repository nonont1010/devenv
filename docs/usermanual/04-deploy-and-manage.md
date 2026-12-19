# 4. Deploy and Manage

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](03-hosts-targets-capacity.md) · [Next →](05-provisioning.md)

## Table of Contents

- [What works today](#what-works-today)
- [Deploy](#deploy)
- [Deploy a container with docker](#deploy-a-container-with-docker)
- [Handles](#handles)
- [Status and destroy](#status-and-destroy)
- [Artifacts](#artifacts)
- [Drivers and maturity](#drivers-and-maturity)
- [Safety properties](#safety-properties)
- [Not available yet](#not-available-yet)

## What works today

| Command | Status |
|---|---|
| `devenv deploy` | **Built** — `local_fs` and `docker` (local daemon only) |
| `devenv manage status` | **Built** — `local_fs`, `docker` |
| `devenv manage destroy` | **Built** — `local_fs`, `docker`, idempotent |
| `deploy --orchestrator kubernetes\|libvirt\|…` | **Not dispatchable yet** → `dependency_fault`, exit `8` |
| `manage logs`, `manage exec` | **Not in CLI** (drivers implement them; dispatch does not expose them) |

`docker` is dispatchable (local daemon only). The other eight orchestrator drivers exist as modules with contract tests, but `dispatch` does not route `deploy`/`manage` to them yet.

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
| `--orchestrator` (default `local_fs`) | `local_fs` or `docker`; others return `dependency_fault` |
| `--host ID` | Recorded in the handle (default `local`) |
| `--dest REL_PATH` | Destination under the payload directory (path-confined) |
| `--workdir DIR` | Where state lives; default is a fresh temp dir |
| `--dry-run` | Plan only |

Keep `--workdir` stable if you want to find the deployment later; the default temp dir is unique per call.

## Deploy a container with docker

`--orchestrator docker` drives the local `docker` CLI only. `--host` must be `local` (or `localhost`); any other value returns `invalid_input` with path `host_id`. The artifact must be kind `oci_image` (an `oci://…` URI or `name:version`) with an explicit `--digest`. Ports are `CONTAINER:HOST` and always bind to `127.0.0.1`; `--restart` takes `no`, `on-failure`, `unless-stopped`, or `always`. A daemon that is down returns `dependency_fault` (retryable); a missing `docker` CLI returns `missing_tool`. `--dry-run` prints the planned `docker run` command in warnings and never runs docker.

```bash
$D deploy --target web --orchestrator docker --kind oci_image --artifact oci://registry.example/app:1.0 --name app --version 1.0 --digest sha256:<64 hex> --port 8080:18080 --env MODE=dev --dry-run
```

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
| `kubernetes`, `libvirt`, `parallels`, `qemu_bsd`, `tart`, `cvm`, `iacforge` | beta | `kubectl`, `lin-devvm`/`win-devvm`, `tart`, `cvm`, `iacforge` |
| `proxmox` | scaffold | state-only |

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

## Not available yet

`devenv build`, `devenv test`, `manage logs|exec`. Local FS registry: [registry](../user/registry.md). Pipeline runner: [pipelines](../user/pipelines.md). Remote Nexus/OCI planned.
