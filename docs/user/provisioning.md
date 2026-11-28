# Host stack provisioning

Use `provision host` to install (or plan) language toolchains on a machine from your local inventory. The command is idempotent: it probes for existing tools and skips install unless you pass `--force`.

## Defaults

The component stack comes from `spec.provisioner.default_stack` in `config/devenv.yaml` (overridable in `config/devenv.local.yaml`). The default set is `rust`, `go`, `java`, and `python`. Optional components (`c`, `cpp`, `csharp`, `goose`) are installable when named explicitly.

## CLI

```bash
devenv provision host --host linux-rolling-01 --dry-run
devenv provision host --host linux-rolling-01 --stack rust,go,python
devenv provision host --host linux-rolling-01 --force
```

Use `--json` for the full command envelope. Point `--local` at your inventory file (or use the committed defaults plus `config/devenv.local.yaml`).

## MCP / HTTP

- MCP tool: `devenv_provision_host` with `host_id`, optional `stack` (array or comma-separated string), `dry_run`, `force`.
- HTTP: `POST /api/command` with `{"name":"provision.host",...}` or `{"name":"devenv_provision_host",...}` (same envelope as CLI).

## Reach

Hosts with `reach.ssh: local` run installers on the current machine. Remote hosts use SSH according to inventory `reach.ssh` and your environment (`DEVENV_SSH_KEY_PATH`, agent, etc.). Use `--dry-run` first to see the plan without mutation.

If provision returns `authz` / “SSH publickey denied”, authorize the control host’s public key on the target (example from a farm host):

```bash
# on the target host (console / already-trusted session):
mkdir -p ~/.ssh && chmod 700 ~/.ssh
# paste the farm host's id_*.pub line into ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys

# from the control host:
ssh -o BatchMode=yes <user>@<target-alias> 'uname -a'
devenv provision host --host linux-rolling-01 --dry-run
devenv provision host --host linux-rolling-01
```