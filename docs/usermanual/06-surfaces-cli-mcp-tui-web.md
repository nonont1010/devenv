# 6. Surfaces: CLI, MCP, TUI, Web

[← Back to Project README](../../README.md) · [GitHub Pages](https://nonont1010.github.io/devenv/) · [Manual index](README.md) · [← Prev](05-provisioning.md) · [Next →](07-troubleshooting-and-faq.md)

## Table of Contents

- [One path, five front ends](#one-path-five-front-ends)
- [The envelope](#the-envelope)
- [CLI](#cli)
- [MCP](#mcp)
- [HTTP API](#http-api)
- [Web UI](#web-ui)
- [TUI](#tui)
- [Choosing a surface](#choosing-a-surface)
- [How parity is verified](#how-parity-is-verified)

## One path, five front ends

![uniform surfaces](../assets/examples/uniform-surfaces.svg)

Every capability is a named command handled by `dispatch(Command) -> Envelope`. The CLI, MCP server, HTTP API, TUI, and web UI only translate input and render the result. There are **12 commands**: `hosts.list`, `hosts.probe`, `hosts.doctor`, `targets.list`, `targets.show`, `orchestrators.list`, `guests.list`, `doctor`, `deploy`, `manage.status`, `manage.destroy`, `provision.host`.

## The envelope

```json
{
  "ok": true,
  "command": "hosts probe",
  "host": "linux-farm-01",
  "started_at": "2026-11-28T23:56:02.131591Z",
  "finished_at": "2026-11-28T23:56:02.145080Z",
  "exit_code": 0,
  "warnings": [],
  "data": { "reports": [ { "host": "linux-farm-01", "ok": false,
                           "checked_tools": ["cvm", "docker", "…"],
                           "missing_tools": ["cvm", "iacforge"], "warnings": [] } ] }
}
```

On failure: `"ok": false`, a non-zero `exit_code`, and `"error": {"code", "message", "path"?, "retryable"}` instead of `data`. Codes and exit numbers: [running.md → exit codes](../running.md#exit-codes). Schema: [`envelope.schema.json`](../../spec/01-software-dev-environment/contracts/envelope.schema.json).

## CLI

```bash
D="uv run devenv --local tests/fixtures/lab.local.yaml"
$D hosts list                 # short human output
$D --json hosts list          # full envelope
$D hosts list --json          # global flags may also follow the subcommand
echo $?                       # == envelope.exit_code
```

Global options: `--json/--no-json`, `--root DIR`, `--local FILE`. Full command table: [running.md → CLI reference](../running.md#cli-reference).

## MCP

The server is a minimal newline-delimited JSON-RPC loop on stdio (no MCP SDK needed): `initialize`, `ping`, `tools/list`, `tools/call`.

```bash
uv run python -m devenv.surfaces.mcp_server
```

Client configuration (any host that launches stdio MCP servers):

```json
{
  "mcpServers": {
    "devenv": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/devenv", "python", "-m", "devenv.surfaces.mcp_server"]
    }
  }
}
```

Tool names are `devenv_` + the command with dots as underscores: `devenv_hosts_list`, `devenv_hosts_probe`, `devenv_hosts_doctor`, `devenv_targets_list`, `devenv_targets_show`, `devenv_orchestrators_list`, `devenv_guests_list`, `devenv_doctor`, `devenv_deploy`, `devenv_manage_status`, `devenv_manage_destroy`, `devenv_provision_host`.

Call example:

```bash
echo '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"devenv_targets_show","arguments":{"target_id":"k8s.default"}}}' \
  | uv run python -m devenv.surfaces.mcp_server | jq '.result.structuredContent.data.target.orchestrator'
```
```text
"kubernetes"
```

The result carries the envelope as `structuredContent` (and as JSON text); `isError` is `true` when `ok` is `false`.

Security:

- **Local stdio only.** Remote unauthenticated MCP is out of scope.
- **No literal secrets.** Arguments named `token`/`password` with a value are rejected (`authz`); pass an env-var name (`token_env`).
- **Optional gate:** on the server set `DEVENV_MCP_REQUIRE_AUTH=1` and `DEVENV_MCP_TOKEN=<secret>`; each call must include `"auth_token_env": "<NAME of a variable holding the same secret>"`. Without a server token the gate fails closed.
- Underscore-prefixed argument keys (test hooks) are stripped before dispatch.
- Interactive, desktop-only operations are not exposed through MCP.

## HTTP API

```bash
uv sync --extra http
uv run devenv-serve                       # http://127.0.0.1:8787, loopback only, NO AUTH
uv run devenv-serve --port 8799 --local tests/fixtures/lab.local.yaml
```

```bash
curl -s localhost:8787/api/health                                 # {"ok":true}
curl -s localhost:8787/api/tools                                  # tool names
curl -s localhost:8787/api/hosts                                  # also /targets /doctor /orchestrators /guests
curl -s -X POST localhost:8787/api/command -H 'content-type: application/json' \
     -d '{"name":"targets.show","args":{"target_id":"local.fs"}}'
```

- `name` accepts `hosts.list` or `devenv_hosts_list` forms.
- `Content-Type: application/json` is required for `POST` (forces a CORS preflight from browsers).
- Bad input → HTTP 400 with an `invalid_input` envelope; every other result is HTTP 200 with the envelope (check `ok`).
- Only `localhost` / `127.0.0.1` / `[::1]` `Host` headers and origins are accepted. **Never expose this port; there is no authentication.** If you need remote access, put an authenticating reverse proxy in front yourself.
- `?root=` and `?local=` query parameters override the config paths per request.

## Web UI

A Vite + React + TypeScript single-page app under [`web/`](../../web/README.md). `devenv-serve` serves `web/dist` at `/` when it exists; otherwise `/` shows a landing page explaining the build.

```bash
cd web && npm install && npm run build      # produces web/dist
cd .. && uv run devenv-serve
```

It is a thin client over the same `/api/*` endpoints: it shows what the CLI shows, no extra capabilities. For development, `npm run dev` in `web/` starts Vite's dev server.

## TUI

```bash
uv sync --extra tui
uv run devenv-tui [--root DIR] [--local FILE]
```

A Textual app with tables for hosts, targets, orchestrators, and guests, a doctor view with per-tool ok/missing lines, and a detail pane for the selected host or target. It calls `dispatch` directly. Without `textual` installed it prints `textual is not installed: pip/uv install devenv[tui]` and exits `2`.

## Choosing a surface

| Need | Use |
|---|---|
| Scripts, CI, cron | CLI with `--json`, branch on exit code |
| AI agents | MCP tools (structured results; no output scraping) |
| Dashboards, custom UIs | HTTP `/api/command` on loopback |
| Exploring interactively | TUI or web UI |

## How parity is verified

`tests/contract/test_surface_parity.py` runs seven cases through core, MCP, and CLI and asserts identical `ok`, `exit_code`, `data` (minus timestamps), and `error.code`; HTTP and provisioning have their own contract tests. The TUI has unit smoke tests only. Details: [EVIDENCE → surface parity](../EVIDENCE.md#surface-parity).
