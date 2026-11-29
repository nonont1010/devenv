# 4. Deploy and Manage

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](03-hosts-targets-capacity.md) · [Next →](05-provisioning.md)

## Table of Contents

- [What works today](#what-works-today)
- [Deploy](#deploy)
- [Handles](#handles)
- [Status and destroy](#status-and-destroy)
- [Artifacts](#artifacts)
- [Drivers and maturity](#drivers-and-maturity)
- [Safety properties](#safety-properties)
- [Not available yet](#not-available-yet)

## What works today

| Command | Status |
|---|---|
| `devenv deploy` | **Built** — `local_fs` orchestrator only |
| `devenv manage status` | **Built** — `local_fs` |
| `devenv manage destroy` | **Built** — `local_fs`, idempotent |
| `deploy --orchestrator docker\|kubernetes\|libvirt\|…` | **Not dispatchable yet** → `dependency_fault`, exit `8` |
| `manage logs`, `manage exec` | **Not in CLI** (drivers implement them; dispatch does not expose them) |

The other nine orchestrator drivers exist as modules with contract tests, but `dispatch` currently routes `deploy`/`manage` only to `local_fs`.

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
| `--orchestrator` (default `local_fs`) | Only `local_fs` works |
| `--host ID` | Recorded in the handle (default `local`) |
| `--dest REL_PATH` | Destination under the payload directory (path-confined) |
| `--workdir DIR` | Where state lives; default is a fresh temp dir |
| `--dry-run` | Plan only |

Keep `--workdir` stable if you want to find the deployment later; the default temp dir is unique per call.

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

For `file` artifacts (the default `--kind`) the CLI hashes the file for you and requires it to exist locally; a missing file or an `oci://…` URI with the default kind exits `2`. For other kinds (`--kind oci`, …) you must pass `--digest sha256:…`. Fetching from a registry is **planned**, not built — non-file artifacts are accepted as metadata only and no driver reachable through `deploy` pulls them.

## Drivers and maturity

```bash
$D --json orchestrators list | jq -r '.data.orchestrators[] | [.name,.maturity] | @tsv'
$D --json guests list | jq -r '.data.guests[] | [.name,.maturity] | @tsv'
```

| Orchestrator | Maturity | Substrate |
|---|---|---|
| `local_fs` | stable | jailed copy (dispatchable) |
| `docker`, `kubernetes`, `libvirt`, `parallels`, `qemu_bsd`, `tart`, `cvm`, `iacforge` | beta | `docker`, `kubectl`, `lin-devvm`/`win-devvm`, `tart`, `cvm`, `iacforge` |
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

`devenv build`, `devenv test`, `devenv pipeline run`, `devenv registry publish|pull`, `manage logs|exec`. Older pages ([`user/targets-and-deploy.md`](../user/targets-and-deploy.md), [`architecture/sequences.md`](../architecture/sequences.md)) describe these as part of the design.
