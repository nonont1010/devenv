"""Typer CLI: parse args → ``dispatch(Command)`` → print envelope."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import typer

from devenv.core.dispatch import Command, dispatch

app = typer.Typer(
    help="Software development environment orchestration.",
    no_args_is_help=True,
    add_completion=False,
)
hosts_app = typer.Typer(help="Host registry.")
targets_app = typer.Typer(help="Build targets.")
orchestrators_app = typer.Typer(help="Orchestrator drivers.")
guests_app = typer.Typer(help="Guest OS drivers.")
manage_app = typer.Typer(help="Deployment lifecycle.")
provision_app = typer.Typer(help="Host stack provisioning.")
pipeline_app = typer.Typer(help="Pipeline runner (verify-gated stages).")
registry_app = typer.Typer(help="Artifact registry (local FS or OCI remote).")
trust_app = typer.Typer(help="Trust via mgtls (env-injected signing).")
lab_app = typer.Typer(help="Lab discovery catalog (ADR 0003).")

app.add_typer(hosts_app, name="hosts")
app.add_typer(targets_app, name="targets")
app.add_typer(orchestrators_app, name="orchestrators")
app.add_typer(guests_app, name="guests")
app.add_typer(manage_app, name="manage")
app.add_typer(provision_app, name="provision")
app.add_typer(pipeline_app, name="pipeline")
app.add_typer(registry_app, name="registry")
app.add_typer(trust_app, name="trust")
app.add_typer(lab_app, name="lab")

class _Opts:
    __slots__ = ("json", "root", "local")

    def __init__(self, *, json_out: bool, root: Path | None, local: Path | None) -> None:
        self.json = json_out
        self.root = root
        self.local = local


@app.callback()
def _global_options(
    ctx: typer.Context,
    json_out: bool = typer.Option(
        False,
        "--json/--no-json",
        help="Print full command envelope JSON.",
    ),
    root: Path | None = typer.Option(None, "--root", exists=False, file_okay=False, resolve_path=True),
    local: Path | None = typer.Option(
        None,
        "--local",
        exists=False,
        file_okay=True,
        dir_okay=False,
        resolve_path=True,
        help="Path to devenv.local.yaml",
    ),
) -> None:
    """Global options apply to all subcommands."""
    ctx.obj = _Opts(json_out=json_out, root=root, local=local)


def _opts(ctx: typer.Context) -> _Opts:
    node = ctx
    while node is not None:
        if isinstance(node.obj, _Opts):
            return node.obj
        node = node.parent
    return _Opts(json_out=False, root=None, local=None)


def _normalize_argv(argv: list[str]) -> list[str]:
    """Move global flags ahead of subcommands (Typer nested groups do not accept them at the tail)."""
    value_flags = {"--root", "--local"}
    globals_out: list[str] = []
    rest: list[str] = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--json", "--no-json"):
            globals_out.append(tok)
            i += 1
            continue
        for flag in value_flags:
            if tok == flag:
                if i + 1 < len(argv):
                    globals_out.extend([tok, argv[i + 1]])
                    i += 2
                else:
                    rest.append(tok)
                    i += 1
                break
            if tok.startswith(flag + "="):
                globals_out.append(tok)
                i += 1
                break
        else:
            rest.append(tok)
            i += 1
    return globals_out + rest


def _emit(ctx: typer.Context, env: dict[str, Any]) -> None:
    if _opts(ctx).json:
        typer.echo(json.dumps(env, indent=2))
    else:
        _print_human(env)
    raise typer.Exit(code=int(env.get("exit_code", 1)))


def _run(ctx: typer.Context, name: str, args: dict[str, Any], *, workdir: Path | None = None) -> None:
    o = _opts(ctx)
    env = dispatch(
        Command(name, args),
        root=o.root,
        local_path=o.local,
        workdir=workdir,
    )
    _emit(ctx, env)


def _artifact_dict(
    artifact: str,
    *,
    kind: str,
    name: str | None,
    version: str,
    digest: str | None,
) -> dict[str, str]:
    uri = artifact
    path: Path | None = None
    if artifact.startswith("file://"):
        parsed = urlparse(artifact)
        path = Path(unquote(parsed.path))
        uri = artifact
    elif "://" not in artifact:
        path = Path(artifact).expanduser().resolve()
        uri = path.as_uri()
    art_name = name or (path.name if path else "artifact")
    art_digest = digest
    if art_digest is None and kind == "file":
        if path is None or not path.is_file():
            raise typer.BadParameter("file artifact requires an existing local path")
        art_digest = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    if art_digest is None:
        raise typer.BadParameter("--digest is required for non-file artifacts")
    out: dict[str, str] = {
        "kind": kind,
        "name": art_name,
        "version": version,
        "digest": art_digest,
        "uri": uri,
    }
    return out


def _split_pair(raw: str, sep: str, flag: str) -> tuple[str, str]:
    left, found, right = raw.partition(sep)
    if not found or not left or not right:
        raise typer.BadParameter(f"{flag} expects LEFT{sep}RIGHT, got {raw!r}")
    return left, right


def _handle_from_cli(
    handle_json: str | None,
    *,
    orchestrator: str | None,
    target_id: str | None,
    host_id: str | None,
    handle_id: str | None,
    created_at: str | None,
) -> dict[str, str]:
    if handle_json:
        try:
            raw = json.loads(handle_json)
        except json.JSONDecodeError as exc:
            raise typer.BadParameter(f"invalid --handle-json: {exc}") from exc
        if not isinstance(raw, dict):
            raise typer.BadParameter("--handle-json must be a JSON object")
        return {k: str(v) for k, v in raw.items()}
    fields = {
        "orchestrator": orchestrator,
        "target_id": target_id,
        "host_id": host_id,
        "id": handle_id,
        "created_at": created_at,
    }
    if any(v for v in fields.values()):
        missing = [k for k, v in fields.items() if not v]
        if missing:
            raise typer.BadParameter(
                f"--handle-json or all handle fields required; missing: {', '.join(missing)}"
            )
        return {k: str(v) for k, v in fields.items() if v is not None}
    raise typer.BadParameter("provide --handle-json or --orchestrator --target-id --host-id --id [--created-at]")


def _print_human(env: dict[str, Any]) -> None:
    cmd = env.get("command", "")
    data = env.get("data") or {}
    if cmd in ("pipeline run", "pipeline status") and data:
        name = data.get("name", "?")
        stages = data.get("stages") or []
        if stages:
            typer.echo(f"pipeline {name}: {'ok' if data.get('ok') else 'FAILED'}")
            for s in stages:
                typer.echo(
                    f"  {s.get('name', '?')}: {s.get('status', '?')}"
                    + (f" — {s.get('detail')}" if s.get("detail") else "")
                )
        elif data.get("status"):
            typer.echo(f"pipeline {name}: {data.get('status')}")
        if not env.get("ok"):
            err = env.get("error") or {}
            typer.echo(f"error [{err.get('code', '?')}]: {err.get('message', 'unknown')}")
        return
    if not env.get("ok"):
        err = env.get("error") or {}
        typer.echo(f"error [{err.get('code', '?')}]: {err.get('message', 'unknown')}")
        return
    if cmd == "hosts list":
        for h in data.get("hosts", []):
            typer.echo(h.get("id", "?"))
    elif cmd == "hosts probe":
        for rep in data.get("reports", []):
            miss = rep.get("missing_tools") or []
            tag = "ok" if rep.get("ok") else f"missing_tools={','.join(miss) or '?'}"
            typer.echo(f"{rep.get('host', '?')}: {tag}")
    elif cmd == "hosts doctor":
        miss = data.get("missing_tools") or []
        tag = "ok" if data.get("ok") else f"missing_tools={','.join(miss) or '?'}"
        typer.echo(f"{data.get('host', '?')}: {tag}")
    elif cmd == "targets list":
        for t in data.get("targets", []):
            typer.echo(t.get("id", "?"))
    elif cmd == "targets show":
        t = data.get("target") or {}
        typer.echo(t.get("id", "?"))
    elif cmd == "orchestrators list":
        for o in data.get("orchestrators", []):
            typer.echo(o.get("name", "?"))
    elif cmd == "guests list":
        for g in data.get("guests", []):
            typer.echo(g.get("name", "?"))
    elif cmd == "doctor":
        summary = "ok" if data.get("ok") else "degraded"
        typer.echo(f"doctor: {summary}")
        for rep in data.get("hosts", []):
            miss = rep.get("missing_tools") or []
            tag = "ok" if rep.get("ok") else f"missing_tools={','.join(miss) or '?'}"
            typer.echo(f"  {rep.get('host', '?')}: {tag}")
        trust = data.get("trust") or {}
        if trust:
            tag = "ok" if trust.get("ok") else "mgtls_missing"
            typer.echo(f"  trust: {tag}")
    elif cmd == "trust doctor":
        tag = "ok" if data.get("ok") else "mgtls_missing"
        typer.echo(f"trust: {tag}")
        if data.get("mgtls_path"):
            typer.echo(f"  mgtls={data['mgtls_path']}")
        typer.echo(
            f"  signing_identity={'set' if data.get('signing_identity_set') else 'unset'}"
        )
    elif cmd == "trust sign":
        typer.echo(f"{data.get('scheme', '?')} {data.get('digest', '?')} {data.get('value', '?')}")
    elif cmd == "trust verify":
        typer.echo("valid" if data.get("valid") else "invalid")
    elif cmd == "deploy":
        h = data.get("handle") or {}
        typer.echo(f"handle id={h.get('id', '?')}")
        if data.get("dry_run"):
            typer.echo("dry_run=true")
    elif cmd == "manage status":
        h = data.get("handle") or {}
        typer.echo(
            f"handle id={h.get('id', '?')} phase={data.get('phase', '?')} "
            f"healthy={data.get('healthy', '?')}"
        )
    elif cmd == "manage destroy":
        h = data.get("handle") or {}
        typer.echo(f"destroyed handle id={h.get('id', '?')}")
    elif cmd == "provision host":
        comps = data.get("components") or []
        for comp in comps:
            typer.echo(f"{comp.get('id', '?')}: {comp.get('status', '?')}")
        if data.get("dry_run"):
            typer.echo("dry_run=true")
    elif cmd in ("registry publish", "registry pull"):
        typer.echo(
            f"{data.get('name', '?')}@{data.get('version', '?')} "
            f"{data.get('digest', '?')} {data.get('uri', '')}".rstrip()
        )
    elif cmd == "build":
        art = data.get("artifact") or data
        if data.get("dry_run"):
            typer.echo(f"build dry_run name={data.get('name')} artifact={data.get('artifact')}")
        else:
            typer.echo(
                f"{art.get('name', '?')}@{art.get('version', '?')} "
                f"{art.get('digest', '?')} published={data.get('published', False)}"
            )
    elif cmd == "test":
        typer.echo(data.get("line") or ("PASS" if data.get("passed") else "FAIL"))
    elif cmd == "lab catalog":
        for entry in data.get("entries") or []:
            typer.echo(
                f"{entry.get('id', '?')} [{entry.get('status', '?')}] "
                f"{entry.get('title', '')}".rstrip()
            )
    elif cmd == "lab catalog get":
        typer.echo(
            f"{data.get('id', '?')} [{data.get('status', '?')}] "
            f"{data.get('title', '')}".rstrip()
        )
        if data.get("summary"):
            typer.echo(f"  {data['summary']}")
    else:
        typer.echo(cmd or "ok")


@hosts_app.command("list")
def hosts_list(ctx: typer.Context) -> None:
    _run(ctx, "hosts.list", {})


@hosts_app.command("probe")
def hosts_probe(
    ctx: typer.Context,
    host: str | None = typer.Option(None, "--host", help="Host id to probe."),
    all_hosts: bool = typer.Option(False, "--all", help="Probe every host."),
) -> None:
    if all_hosts and host:
        raise typer.BadParameter("use either --host or --all, not both")
    if all_hosts:
        args: dict[str, Any] = {"all": True}
    elif host:
        args = {"host_id": host}
    else:
        raise typer.BadParameter("hosts probe requires --host ID or --all")
    _run(ctx, "hosts.probe", args)


@hosts_app.command("doctor")
def hosts_doctor(
    ctx: typer.Context,
    host: str = typer.Option(..., "--host", help="Host id."),
) -> None:
    _run(ctx, "hosts.doctor", {"host_id": host})


@targets_app.command("list")
def targets_list(ctx: typer.Context) -> None:
    _run(ctx, "targets.list", {})


@targets_app.command("show")
def targets_show(ctx: typer.Context, target_id: str = typer.Argument(..., help="Target id.")) -> None:
    _run(ctx, "targets.show", {"target_id": target_id})


@orchestrators_app.command("list")
def orchestrators_list(ctx: typer.Context) -> None:
    _run(ctx, "orchestrators.list", {})


@guests_app.command("list")
def guests_list(ctx: typer.Context) -> None:
    _run(ctx, "guests.list", {})


@app.command("doctor")
def doctor_cmd(ctx: typer.Context) -> None:
    _run(ctx, "doctor", {})


@app.command("deploy")
def deploy_cmd(
    ctx: typer.Context,
    target: str = typer.Option(..., "--target", help="Target id."),
    artifact: str = typer.Option(..., "--artifact", help="Artifact URI or local path."),
    kind: str = typer.Option("file", "--kind"),
    name: str | None = typer.Option(None, "--name"),
    version: str = typer.Option("0", "--version"),
    digest: str | None = typer.Option(None, "--digest"),
    orchestrator: str = typer.Option("local_fs", "--orchestrator"),
    host: str | None = typer.Option(None, "--host", help="Host id (default local)."),
    dest: str | None = typer.Option(None, "--dest", help="Relative dest under workdir (local_fs)."),
    port: list[str] | None = typer.Option(
        None, "--port", help="CONTAINER:HOST port, bound to 127.0.0.1 (docker; repeatable)."),
    env: list[str] | None = typer.Option(None, "--env", help="KEY=VALUE (docker; repeatable)."),
    restart: str | None = typer.Option(None, "--restart", help="Restart policy (docker)."),
    config_json: str | None = typer.Option(
        None, "--config-json", help='Driver config JSON object, e.g. \'{"vm_name": "dev1"}\' (libvirt, kubernetes, parallels, qemu_bsd, tart, proxmox, cvm, iacforge).'),
    dry_run: bool = typer.Option(False, "--dry-run"),
    workdir: Path | None = typer.Option(
        None,
        "--workdir",
        file_okay=False,
        dir_okay=True,
        resolve_path=True,
    ),
) -> None:
    art = _artifact_dict(artifact, kind=kind, name=name, version=version, digest=digest)
    args: dict[str, Any] = {
        "target_id": target,
        "artifact": art,
        "orchestrator": orchestrator,
        "dry_run": dry_run,
    }
    if host is not None:
        args["host_id"] = host
    config: dict[str, Any] = {}
    if config_json is not None:
        try:
            parsed = json.loads(config_json)
        except ValueError as exc:
            raise typer.BadParameter(f"--config-json is not valid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise typer.BadParameter("--config-json must be a JSON object")
        config.update(parsed)
    if dest is not None:
        config["dest"] = dest
    if port:
        config["ports"] = dict(_split_pair(p, ":", "--port") for p in port)
    if env:
        config["env"] = dict(_split_pair(e, "=", "--env") for e in env)
    if restart is not None:
        config["restart"] = restart
    if config:
        args["config"] = config
    _run(ctx, "deploy", args, workdir=workdir)


@manage_app.command("status")
def manage_status(
    ctx: typer.Context,
    handle_json: str | None = typer.Option(None, "--handle-json"),
    orchestrator: str | None = typer.Option(None, "--orchestrator"),
    target_id: str | None = typer.Option(None, "--target-id"),
    host_id: str | None = typer.Option(None, "--host-id"),
    handle_id: str | None = typer.Option(None, "--id"),
    created_at: str | None = typer.Option(None, "--created-at", help="Required with discrete handle fields."),
    workdir: Path | None = typer.Option(
        None, "--workdir", file_okay=False, dir_okay=True, resolve_path=True,
        help="State dir used at deploy time (libvirt/kubernetes/parallels/qemu_bsd/tart/proxmox/cvm/iacforge default: <repo>/target/devenv)."),
) -> None:
    handle = _handle_from_cli(
        handle_json,
        orchestrator=orchestrator,
        target_id=target_id,
        host_id=host_id,
        handle_id=handle_id,
        created_at=created_at,
    )
    _run(ctx, "manage.status", {"handle": handle}, workdir=workdir)


@provision_app.command("host")
def provision_host_cmd(
    ctx: typer.Context,
    host: str = typer.Option(..., "--host", help="Host inventory id."),
    stack: str | None = typer.Option(
        None,
        "--stack",
        help="Comma-separated component ids (default: config provisioner.default_stack).",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Plan only; no remote mutation."),
    force: bool = typer.Option(False, "--force", help="Re-run installers even if probe says present."),
) -> None:
    args: dict[str, Any] = {"host_id": host, "dry_run": dry_run, "force": force}
    if stack is not None:
        args["stack"] = [part.strip() for part in stack.split(",") if part.strip()]
    _run(ctx, "provision.host", args)


@manage_app.command("destroy")
def manage_destroy(
    ctx: typer.Context,
    handle_json: str | None = typer.Option(None, "--handle-json"),
    orchestrator: str | None = typer.Option(None, "--orchestrator"),
    target_id: str | None = typer.Option(None, "--target-id"),
    host_id: str | None = typer.Option(None, "--host-id"),
    handle_id: str | None = typer.Option(None, "--id"),
    created_at: str | None = typer.Option(None, "--created-at"),
    force: bool = typer.Option(False, "--force"),
    workdir: Path | None = typer.Option(
        None, "--workdir", file_okay=False, dir_okay=True, resolve_path=True,
        help="State dir used at deploy time (libvirt/kubernetes/parallels/qemu_bsd/tart/proxmox/cvm/iacforge default: <repo>/target/devenv)."),
) -> None:
    handle = _handle_from_cli(
        handle_json,
        orchestrator=orchestrator,
        target_id=target_id,
        host_id=host_id,
        handle_id=handle_id,
        created_at=created_at,
    )
    _run(ctx, "manage.destroy", {"handle": handle, "force": force}, workdir=workdir)


@pipeline_app.command("run")
def pipeline_run_cmd(
    ctx: typer.Context,
    path: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True, help="Pipeline YAML path."),
    workdir: Path | None = typer.Option(None, "--workdir", help="State directory root (default: <repo>/target/devenv)."),
    stop_on_fail: bool = typer.Option(True, "--stop-on-fail/--no-stop-on-fail"),
) -> None:
    args: dict[str, Any] = {"path": str(path), "stop_on_fail": stop_on_fail}
    if workdir is not None:
        args["workdir"] = str(workdir)
    _run(ctx, "pipeline.run", args)


@pipeline_app.command("status")
def pipeline_status_cmd(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Pipeline metadata.name"),
    workdir: Path | None = typer.Option(None, "--workdir"),
) -> None:
    args: dict[str, Any] = {"name": name}
    if workdir is not None:
        args["workdir"] = str(workdir)
    _run(ctx, "pipeline.status", args)


@registry_app.command("publish")
def registry_publish_cmd(
    ctx: typer.Context,
    path: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True, help="Source file to publish."),
    name: str = typer.Option(..., "--name", help="Artifact name."),
    version: str = typer.Option(..., "--version", help="Artifact version."),
    kind: str = typer.Option("file", "--kind", help="Artifact kind (default: file)."),
    platform: str | None = typer.Option(None, "--platform", help="e.g. linux/amd64"),
    root: Path | None = typer.Option(None, "--root", help="Local registry root directory."),
    backend: str = typer.Option("local", "--backend", help="Registry backend: local | oci."),
    base_url: str | None = typer.Option(None, "--base-url", help="OCI registry root URL (required for --backend oci)."),
    require_token: bool = typer.Option(False, "--require-token", help="Require DEVENV_REGISTRY_TOKEN (or --token-env)."),
    token_env: str = typer.Option("DEVENV_REGISTRY_TOKEN", "--token-env", help="Env var NAME holding the registry token."),
) -> None:
    args: dict[str, Any] = {
        "path": str(path),
        "name": name,
        "version": version,
        "kind": kind,
        "backend": backend,
        "require_token": require_token,
        "token_env": token_env,
    }
    if platform is not None:
        args["platform"] = platform
    if root is not None:
        args["root"] = str(root)
    if base_url is not None:
        args["base_url"] = base_url
    _run(ctx, "registry.publish", args)


@registry_app.command("pull")
def registry_pull_cmd(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Artifact name."),
    dest: Path = typer.Option(..., "--dest", help="Destination path for the pulled blob."),
    version: str | None = typer.Option(None, "--version", help="Artifact version (default: latest)."),
    digest: str | None = typer.Option(None, "--digest", help="Expected digest (sha256:...)."),
    root: Path | None = typer.Option(None, "--root", help="Local registry root directory."),
    backend: str = typer.Option("local", "--backend", help="Registry backend: local | oci."),
    base_url: str | None = typer.Option(None, "--base-url", help="OCI registry root URL (required for --backend oci)."),
    require_token: bool = typer.Option(False, "--require-token", help="Require DEVENV_REGISTRY_TOKEN (or --token-env)."),
    token_env: str = typer.Option("DEVENV_REGISTRY_TOKEN", "--token-env", help="Env var NAME holding the registry token."),
) -> None:
    args: dict[str, Any] = {
        "name": name,
        "dest": str(dest),
        "backend": backend,
        "require_token": require_token,
        "token_env": token_env,
    }
    if version is not None:
        args["version"] = version
    if digest is not None:
        args["digest"] = digest
    if root is not None:
        args["root"] = str(root)
    if base_url is not None:
        args["base_url"] = base_url
    _run(ctx, "registry.pull", args)


@app.command("build")
def build_cmd(
    ctx: typer.Context,
    name: str = typer.Option(..., "--name", help="Artifact name."),
    version: str = typer.Option(..., "--version", help="Artifact version."),
    artifact: Path = typer.Option(..., "--artifact", help="Output file path produced by the build."),
    command: str | None = typer.Option(None, "--command", help="Optional shell-split build command to run first."),
    kind: str = typer.Option("file", "--kind", help="Artifact kind (default: file)."),
    platform: str | None = typer.Option(None, "--platform"),
    publish: bool = typer.Option(False, "--publish", help="Also publish into the local registry."),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    args: dict[str, Any] = {
        "name": name,
        "version": version,
        "artifact": str(artifact),
        "kind": kind,
        "publish": publish,
        "dry_run": dry_run,
    }
    if command is not None:
        args["command"] = command
    if platform is not None:
        args["platform"] = platform
    _run(ctx, "build", args)


@app.command("test")
def test_cmd(
    ctx: typer.Context,
    tier: str | None = typer.Option(None, "--tier", help="verify.sh --tier CSV."),
    quick: bool = typer.Option(False, "--quick", help="verify.sh --quick."),
    only: list[str] | None = typer.Option(None, "--only", help="verify.sh --only stage (repeatable)."),
) -> None:
    args: dict[str, Any] = {"quick": quick}
    if tier is not None:
        args["tier"] = tier
    if only:
        args["only"] = only
    _run(ctx, "test", args)


@trust_app.command("doctor")
def trust_doctor_cmd(ctx: typer.Context) -> None:
    _run(ctx, "trust.doctor", {})


@trust_app.command("sign")
def trust_sign_cmd(
    ctx: typer.Context,
    digest: str = typer.Option(..., "--digest", help="Artifact digest (sha256:...)."),
    scheme: str = typer.Option("mgtls", "--scheme", help="Signature scheme (mgtls|ad_hoc)."),
) -> None:
    """Sign a digest using DEVENV_SIGNING_IDENTITY (never pass the secret on the CLI)."""
    _run(ctx, "trust.sign", {"digest": digest, "scheme": scheme})


@trust_app.command("verify")
def trust_verify_cmd(
    ctx: typer.Context,
    digest: str = typer.Option(..., "--digest", help="Artifact digest (sha256:...)."),
    scheme: str = typer.Option(..., "--scheme", help="Signature scheme (mgtls|ad_hoc)."),
    value: str = typer.Option(..., "--value", help="Detached signature value (hex)."),
) -> None:
    _run(ctx, "trust.verify", {"digest": digest, "scheme": scheme, "value": value})


@lab_app.command("catalog")
def lab_catalog_cmd(
    ctx: typer.Context,
    base_url: str | None = typer.Option(
        None,
        "--base-url",
        help="Optional public HTTP base for connection hints (no trailing slash).",
    ),
) -> None:
    args: dict[str, Any] = {}
    if base_url is not None:
        args["base_url"] = base_url
    _run(ctx, "lab.catalog", args)


@lab_app.command("catalog-get")
def lab_catalog_get_cmd(
    ctx: typer.Context,
    entry_id: str = typer.Argument(..., help="Catalog entry id (e.g. devenv.mcp.stdio)."),
    base_url: str | None = typer.Option(
        None,
        "--base-url",
        help="Optional public HTTP base for connection hints (no trailing slash).",
    ),
) -> None:
    args: dict[str, Any] = {"entry_id": entry_id}
    if base_url is not None:
        args["base_url"] = base_url
    _run(ctx, "lab.catalog_get", args)


def main() -> None:
    sys.argv[1:] = _normalize_argv(sys.argv[1:])
    app()


if __name__ == "__main__":
    main()