# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `secret_refs` with `keychain: true` fall back to the OS keychain (macOS `security`, Linux `secret-tool`); used by `registry publish|pull` and `trust`.
- deploy/manage dispatch now reaches the docker orchestrator (local daemon only); new deploy flags --port, --env, --restart.
- deploy/manage dispatch now reaches the libvirt orchestrator (local host only); new deploy flag --config-json and manage status/destroy flag --workdir.
- deploy/manage dispatch now reaches the kubernetes orchestrator (local kubectl only); new kubernetes config key `context` selects the kubeconfig context and is recorded so status/destroy reach the same cluster.
- deploy/manage dispatch now reaches the parallels (local macOS host only) and qemu_bsd (local host only) orchestrators, both over the `win-devvm` scripts (`DEVENV_WIN_DEVVM_ROOT`).
- deploy/manage dispatch now reaches the tart orchestrator (local macOS host only); replacing a deployment stops the old VM first.
- deploy/manage dispatch now reaches the proxmox orchestrator (local Linux host only). It is still a state-only scaffold: no VM is created, and `manage status` now reports `unknown` (not healthy) instead of `running`.
- deploy/manage dispatch now reaches the cvm and iacforge orchestrators (local host only), so every orchestrator is routed.
- deploy/manage now refuse a local-only orchestrator whose driver does not list the local OS in `platforms` with `unsupported_platform` (exit 6) before anything runs, dry-run included: e.g. `parallels` off macOS, `libvirt` off Linux.
- Authenticated LAN MCP/HTTP control plane (ADR 0003 option B): `devenv-lan` on `:8791` exposes full MCP tools via `POST /api/command` with the same Bearer / bind rules as `devenv-lab-catalog`
- Catalog entry `devenv.mcp.lan` marked `available` with `transport: lan_mcp`
- Streamable MCP on `devenv-lan`: `GET|POST /mcp` (JSON-RPC; SSE when preferred)
- OCI remote registry backend: `registry publish|pull --backend oci --base-url` (token required)
- Standalone `devenv build` and `devenv test` (verify.sh gate) on CLI/MCP/dispatch

### Changed

- `manage status` reports `running` only when the backend confirms it: `tart`, `libvirt`, `parallels`, `qemu_bsd` and `kubernetes` query it (`unknown` if they cannot), a finished `cvm` task is `stopped` and healthy, and `iacforge` is `unknown`.
- **Breaking:** authenticated `devenv-lan` callers are read-only (list, show, doctor, status) unless the server sets `DEVENV_LAB_ALLOW_WRITE=1`; `?root=` / `?local=` need it too.
- With writes allowed, `cvm` and `iacforge` deploy/destroy still need `DEVENV_LAB_ALLOW_SPEND=1`.

### Fixed

- deploy/manage now default to `<repo>/target/devenv` for `local_fs` (and `docker`) instead of a new temp directory per call, so redeploys are idempotent across CLI and MCP.
- cvm: run the one-shot form `cvm [OPTIONS] -- TASK` (`cvm run` targets a named VM); `logs` no longer falls back to `cvm logs`, which would start an agent.
- iacforge: drop the nonexistent `--provider` flag (the `provider` config key is now rejected), pass `--engine` to destroy, keep state when destroy fails, and refuse a changed stack path or engine.
- tart: a failed `tart set` now removes the clone, a failed delete of the old VM stops a replacement, and a failed replacement clone no longer reports the old VM as deployed.

### Security

- LAN MCP refuses non-loopback bind without `DEVENV_LAB_TOKEN`; authz tests cover Bearer gate
- Streamable `/mcp` rejects disallowed `Origin` headers (DNS-rebinding guard)

## [v0.1.0] - 2026-12-06

First tagged release of the devenv control plane (facade over host/VM/K8s orchestration).

### Added

- CLI and MCP surfaces for lab operations (dispatch, status, provision paths)
- Local artifact registry (filesystem store) with CLI/MCP contracts and authz tests
- Trust / mgtls HMAC identity helpers for signed lab requests
- Lab discovery catalog (option C): loopback HTTP/MCP catalog; Bearer token for off-loopback
- Bootstrap path via `config/devenv.local.yaml.example` and host-bootstrap checklist
- System reference matrix tests (TC-23–25) gated by `DEVENV_SYSTEM=1`
- Pipeline runner wiring and iacforge ADR
- Neon-grid docs suite, brand kit, GitHub Pages docs hub with in-page Markdown viewer
- ADRs for artifact registry backend and lab discovery MCP

### Security

- Registry and trust surfaces covered by dedicated authz tests
- Lab catalog requires `DEVENV_LAB_TOKEN` when not bound to loopback

### Documentation

- User guides for bootstrap, registry, trust, and lab discovery
- As-built, architecture, testing, and handoff docs aligned to milestone closeout
