"""Single core command path: ``dispatch(Command) -> Envelope`` (CLI/MCP are thin adapters).

Every capability is a named command. ``dispatch`` never raises: all failures are
mapped to schema-valid error envelopes.

Note: orchestrator/guest contract types still live in ``devenv.orchestrators.types``
and ``devenv.guests.types``; unifying them under ``devenv.core`` is deferred.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config, load_config, secret_environ
from .doctor import doctor as run_doctor
from .envelope import error_envelope, ok_envelope, utc_now_iso, validate_envelope
from .errors import DevenvError
from .hosts import build_hosts, hosts_list_envelope
from .targets import build_targets, targets_list_envelope

__all__ = ["Command", "dispatch", "COMMANDS"]

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SECRET_FLAGS = ("token", "password", "signing_identity")
_DEFAULT_ORCH = "local_fs"
_SIGNING_ENV = "DEVENV_SIGNING_IDENTITY"
# every registered orchestrator is dispatchable; all but local_fs drive the local host only
# (host_id names the machine running the tool; the kubernetes cluster is config.context)
_LOCAL_ONLY_ORCHS = frozenset(
    {"docker", "libvirt", "kubernetes", "parallels", "qemu_bsd", "tart", "proxmox", "cvm", "iacforge"})
_STATEFUL_ORCHS = _LOCAL_ONLY_ORCHS - {"docker"}
# VmFacadeDriver subclasses share one constructor: (runner, tool_root=...)
_VM_FACADE_ORCHS = frozenset({"libvirt", "parallels", "qemu_bsd"})
_LOCAL_HOST_IDS = frozenset({"local", "localhost"})
_PLATFORM_FAMILIES = ("linux", "darwin", "freebsd", "openbsd")
# these spend money (agent runs) or change infrastructure: network callers need an explicit opt-in
_REMOTE_GATED_ORCHS = frozenset({"cvm", "iacforge"})
_REMOTE_OPT_IN_ENV = "DEVENV_LAB_ALLOW_SPEND"
# network callers are read-only unless the server opts in (default deny: new commands are not listed)
_REMOTE_WRITE_ENV = "DEVENV_LAB_ALLOW_WRITE"
_REMOTE_READ_ONLY = frozenset({
    "hosts.list", "hosts.probe", "hosts.doctor", "targets.list", "targets.show", "orchestrators.list",
    "guests.list", "doctor", "manage.status", "pipeline.status", "trust.doctor",
    "lab.catalog", "lab.catalog_get",
})


@dataclass(frozen=True)
class Command:
    name: str  # dotted: "hosts.list", "targets.show", ...
    args: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class _Ctx:
    root: Path
    local_path: Path | None
    config: Config | None
    workdir: Path | None
    args: Mapping[str, Any]
    host: str = "local"
    remote: bool = False  # caller reached us over an authenticated network surface

    def cfg(self) -> Config:
        if self.config is None:
            self.config = load_config(self.root, local_path=self.local_path)
        return self.config


# ---------------------------------------------------------------- helpers
def _bad(msg: str, path: str | None = None) -> DevenvError:
    return DevenvError("invalid_input", msg, path=path)


def _req_str(args: Mapping[str, Any], key: str) -> str:
    v = args.get(key)
    if not isinstance(v, str) or not v:
        raise _bad(f"missing or invalid argument: {key}", key)
    return v


def _reject_literal_secrets(args: Mapping[str, Any]) -> None:
    def scan(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for k, v in node.items():
                p = f"{path}.{k}" if path else str(k)
                if str(k).lower() in _SECRET_FLAGS and isinstance(v, str) and v:
                    env_key = f"{k}_env"
                    raise DevenvError(
                        "authz",
                        f"literal {k} values are not accepted; use {env_key} (environment variable name)",
                        path=p,
                    )
                scan(v, p)

    scan(args, "")


def _map_error(exc: BaseException) -> DevenvError:
    from ..orchestrators import types as ot

    if isinstance(exc, DevenvError):
        return exc
    if isinstance(exc, (ot.ConfigError, ot.PathConfinementError, ot.DigestMismatchError)):
        return DevenvError("invalid_input", str(exc))
    if isinstance(exc, ot.MissingToolError):
        return DevenvError("missing_tool", str(exc))
    if isinstance(exc, ot.UnknownDriverError):
        return DevenvError("unknown_orchestrator", str(exc))
    if isinstance(exc, ot.DriverUnavailableError):
        return DevenvError("dependency_fault", str(exc), retryable=True)
    if isinstance(exc, ot.OrchestratorError):
        return DevenvError("dependency_fault", str(exc))
    return DevenvError("internal", f"internal error: {type(exc).__name__}")


def _secret_env(c: _Ctx, env_name: str) -> Mapping[str, str]:
    """Environment for a secret consumer; the OS keychain is never read for network callers."""
    if c.remote:
        return os.environ
    return secret_environ(c.cfg(), env_name, runner=c.args.get("_keychain_runner"))


def _gate_remote(c: _Ctx, orch: str) -> None:
    if c.remote and orch in _REMOTE_GATED_ORCHS and os.environ.get(_REMOTE_OPT_IN_ENV) != "1":
        raise DevenvError(
            "authz",
            f"orchestrator {orch!r} is local-only; set {_REMOTE_OPT_IN_ENV}=1 on the server to allow network callers",
            path="orchestrator",
        )


def _gate_read_only(c: _Ctx, name: str) -> None:
    if not c.remote or os.environ.get(_REMOTE_WRITE_ENV) == "1":
        return
    hint = f"set {_REMOTE_WRITE_ENV}=1 on the server to allow it"
    if name not in _REMOTE_READ_ONLY:
        raise DevenvError("authz", f"network callers are read-only: {name} is refused; {hint}", path="name")
    if name == "pipeline.status":  # these choose which file is read
        pipeline = str(c.args.get("name", ""))
        if c.args.get("workdir") is not None or "/" in pipeline or "\\" in pipeline or pipeline == "..":
            raise DevenvError("authz", f"network callers cannot choose paths; {hint}", path="workdir")


# ---------------------------------------------------------------- handlers
def _hosts_list(c: _Ctx) -> dict:
    return hosts_list_envelope(c.cfg())


def _targets_list(c: _Ctx) -> dict:
    return targets_list_envelope(c.cfg())


def _targets_show(c: _Ctx) -> dict:
    tid = _req_str(c.args, "target_id")
    started = utc_now_iso()
    cfg = c.cfg()
    t = build_targets(cfg).get(tid)
    return ok_envelope("targets show", {"target": t.to_dict()}, started_at=started, warnings=cfg.warnings)


def _which(c: _Ctx) -> Callable[[str], str | None]:
    w = c.args.get("_which")
    return w if callable(w) else shutil.which


def _hosts_probe(c: _Ctx) -> dict:
    started = utc_now_iso()
    cfg = c.cfg()
    reg = build_hosts(cfg)
    host_id = c.args.get("host_id")
    if c.args.get("all"):
        hosts = reg.list()
    elif isinstance(host_id, str) and host_id:
        hosts = [reg.get(host_id)]
        c.host = host_id
    else:
        raise _bad("hosts probe requires host_id or all=true", "host_id")
    which = _which(c)
    reports = [run_doctor(h, which=which).to_dict() for h in hosts]
    return ok_envelope("hosts probe", {"reports": reports}, host=c.host, started_at=started,
                       warnings=cfg.warnings)


def _hosts_doctor(c: _Ctx) -> dict:
    started = utc_now_iso()
    host_id = _req_str(c.args, "host_id")
    c.host = host_id
    cfg = c.cfg()
    rep = run_doctor(build_hosts(cfg).get(host_id), which=_which(c))
    return ok_envelope("hosts doctor", rep.to_dict(), host=host_id, started_at=started,
                       warnings=cfg.warnings)


def _doctor(c: _Ctx) -> dict:
    from ..trust import doctor as trust_doctor

    started = utc_now_iso()
    cfg = c.cfg()
    which = _which(c)
    reports = [run_doctor(h, which=which) for h in build_hosts(cfg).list()]
    trust = trust_doctor(which=which)
    warnings = list(cfg.warnings) + list(trust.warnings)
    data = {
        "hosts": [r.to_dict() for r in reports],
        "trust": trust.to_dict(),
        "ok": all(r.ok for r in reports),
    }
    return ok_envelope("doctor", data, started_at=started, warnings=warnings)


def _orchestrators_list(c: _Ctx) -> dict:
    from ..orchestrators.registry import ORCHESTRATOR_MODULES, get_module

    started = utc_now_iso()
    items: list[dict] = []
    warnings: list[str] = []
    for name in sorted(ORCHESTRATOR_MODULES):
        try:
            d = get_module(name).DRIVER
            items.append({
                "name": name,
                "maturity": str(getattr(d, "maturity", "unknown")),
                "platforms": sorted(getattr(d, "platforms", ())),
                "target_kinds": sorted(getattr(d, "target_kinds", ())),
            })
        except Exception as exc:  # a broken driver module must not hide the others
            warnings.append(f"orchestrator {name} unavailable: {type(exc).__name__}")
    return ok_envelope("orchestrators list", {"orchestrators": items}, started_at=started, warnings=warnings)


def _guests_list(c: _Ctx) -> dict:
    from ..guests.registry import GUEST_MODULES, get_module

    started = utc_now_iso()
    items: list[dict] = []
    warnings: list[str] = []
    for name in sorted(GUEST_MODULES):
        try:
            d = get_module(name).DRIVER
            items.append({
                "name": name,
                "os": str(getattr(d, "os", "unknown")),
                "arches": sorted(getattr(d, "arches", ())),
                "host_backends": sorted(getattr(d, "host_backends", ())),
                "maturity": str(getattr(d, "maturity", "unknown")),
            })
        except Exception as exc:
            warnings.append(f"guest driver {name} unavailable: {type(exc).__name__}")
    return ok_envelope("guests list", {"guests": items}, started_at=started, warnings=warnings)


def _local_platform(c: _Ctx) -> str:
    """OS family of the machine running the tool, in driver ``platforms`` vocabulary."""
    raw = c.args.get("_platform")
    plat = raw if isinstance(raw, str) and raw else sys.platform
    if plat.startswith(("win", "cygwin")):
        return "windows"
    for family in _PLATFORM_FAMILIES:
        if plat.startswith(family):
            return family
    return plat


def _driver(c: _Ctx, name: str, host_id: str):
    from ..orchestrators.registry import ORCHESTRATOR_MODULES, get_driver

    if name not in ORCHESTRATOR_MODULES:
        raise DevenvError("unknown_orchestrator", f"unknown orchestrator: {name!r}")
    driver = get_driver(name)
    if name in _LOCAL_ONLY_ORCHS:
        if host_id not in _LOCAL_HOST_IDS:
            raise _bad(
                f"orchestrator {name!r} drives the local host only; host_id must be 'local', got {host_id!r}",
                "host_id",
            )
        # the driver declares where it can run; core only enforces it (no per-driver platform ifs)
        plat = _local_platform(c)
        supported = frozenset(getattr(driver, "platforms", ()))
        if plat not in supported:
            raise DevenvError(
                "unsupported_platform",
                f"orchestrator {name!r} runs on {', '.join(sorted(supported))} only; this machine is {plat}",
            )
    runner = c.args.get("_runner")
    if callable(getattr(runner, "run", None)):
        if name == "docker":
            from ..orchestrators.docker import DockerDriver

            return DockerDriver(runner=runner)
        if name in _VM_FACADE_ORCHS:
            return type(driver)(runner, tool_root=c.args.get("_tool_root"))
        if name == "kubernetes":
            from ..orchestrators.kubernetes import KubernetesDriver

            return KubernetesDriver(runner=runner)
        if name == "tart":
            from ..orchestrators.tart import TartDriver

            return TartDriver(runner=runner)
        if name == "cvm":
            from ..orchestrators.cvm import CvmDriver

            return CvmDriver(runner=runner)
        if name == "iacforge":
            from ..orchestrators.iacforge import IacforgeDriver

            return IacforgeDriver(runner=runner)
        if name == "proxmox":
            return type(driver)(runner=runner)
    return driver


def _workdir(c: _Ctx) -> Path:
    # stable by default: state written by one call (CLI or MCP) must be found by the next
    return c.workdir if c.workdir is not None else c.root / "target" / "devenv"


def _confine_handle(c: _Ctx, h) -> None:
    if h.orchestrator not in _STATEFUL_ORCHS:
        return
    base = (_workdir(c) / h.orchestrator).resolve()
    if not Path(h.id).resolve().is_relative_to(base):
        raise _bad(f"handle.id must live under the {h.orchestrator} state dir {base}", "handle.id")


def _artifact(raw: Any):
    from ..orchestrators.types import ArtifactRef

    if not isinstance(raw, Mapping):
        raise _bad("artifact must be an object", "artifact")
    for k in ("kind", "name", "version", "digest"):
        if not isinstance(raw.get(k), str) or not raw[k]:
            raise _bad(f"artifact.{k} is required", f"artifact.{k}")
    allowed = {"kind", "name", "version", "digest", "uri", "platform"}
    extra = sorted(set(raw) - allowed)
    if extra:
        raise _bad(f"unknown artifact fields: {extra}", "artifact")
    return ArtifactRef(**{k: raw[k] for k in allowed if raw.get(k) is not None})


def _handle(raw: Any):
    from ..orchestrators.types import DeploymentHandle

    if not isinstance(raw, Mapping):
        raise _bad("handle must be an object", "handle")
    fields = ("orchestrator", "target_id", "host_id", "id", "created_at")
    for k in fields:
        if not isinstance(raw.get(k), str) or not raw[k]:
            raise _bad(f"handle.{k} is required", f"handle.{k}")
    return DeploymentHandle(**{k: raw[k] for k in fields})


def _handle_dict(h) -> dict:
    return {k: getattr(h, k) for k in ("orchestrator", "target_id", "host_id", "id", "created_at")}


def _deploy(c: _Ctx) -> dict:
    from ..orchestrators.types import DeployRequest

    started = utc_now_iso()
    a = c.args
    target_id = _req_str(a, "target_id")
    artifact = _artifact(a.get("artifact"))
    orch = a.get("orchestrator") or _DEFAULT_ORCH
    if not isinstance(orch, str):
        raise _bad("orchestrator must be a string", "orchestrator")
    host_id = a.get("host_id") or "local"
    if not isinstance(host_id, str):
        raise _bad("host_id must be a string", "host_id")
    config = a.get("config") or {}
    if not isinstance(config, Mapping):
        raise _bad("config must be an object", "config")
    c.host = host_id
    driver = _driver(c, orch, host_id)
    if not a.get("dry_run", False):
        _gate_remote(c, orch)
    workdir = _workdir(c)
    req = DeployRequest(target_id, host_id, artifact, dict(config), workdir, bool(a.get("dry_run", False)))
    res = driver.deploy(req)
    data = {
        "handle": _handle_dict(res.handle),
        "endpoints": dict(res.endpoints),
        "warnings": list(res.warnings),
        "dry_run": req.dry_run,
    }
    return ok_envelope("deploy", data, host=host_id, started_at=started, warnings=list(res.warnings))


def _manage_status(c: _Ctx) -> dict:
    started = utc_now_iso()
    h = _handle(c.args.get("handle"))
    c.host = h.host_id
    driver = _driver(c, h.orchestrator, h.host_id)
    _confine_handle(c, h)
    st = driver.status(h)
    data = {"handle": _handle_dict(h), "phase": st.phase, "healthy": st.healthy,
            "message": st.message, "raw": dict(st.raw)}
    return ok_envelope("manage status", data, host=h.host_id, started_at=started)


def _manage_destroy(c: _Ctx) -> dict:
    started = utc_now_iso()
    h = _handle(c.args.get("handle"))
    c.host = h.host_id
    driver = _driver(c, h.orchestrator, h.host_id)
    _gate_remote(c, h.orchestrator)
    _confine_handle(c, h)
    driver.destroy(h, force=bool(c.args.get("force", False)))
    return ok_envelope("manage destroy", {"handle": _handle_dict(h), "destroyed": True},
                       host=h.host_id, started_at=started)


def _coerce_stack(raw: Any) -> list[str]:
    if isinstance(raw, str):
        return [p.strip() for p in raw.split(",") if p.strip()]
    if isinstance(raw, list):
        out: list[str] = []
        for i, item in enumerate(raw):
            if not isinstance(item, str) or not item:
                raise _bad("stack entries must be non-empty strings", f"stack[{i}]")
            if "," in item:
                out.extend(p.strip() for p in item.split(",") if p.strip())
            else:
                out.append(item)
        return out
    raise _bad("stack must be a list or comma-separated string", "stack")


def _provision_host(c: _Ctx) -> dict:
    try:
        from ..provision import provision_host, resolve_stack
    except ImportError as exc:
        raise DevenvError(
            "dependency_fault",
            f"provisioner module unavailable: {exc}",
            retryable=True,
        ) from exc

    started = utc_now_iso()
    host_id = _req_str(c.args, "host_id")
    c.host = host_id
    cfg = c.cfg()
    host = build_hosts(cfg).get(host_id)
    prov = cfg.spec.get("provisioner") or {}
    config_default = list(prov.get("default_stack") or [])
    stack_arg = c.args.get("stack")
    requested = _coerce_stack(stack_arg) if stack_arg is not None else None
    stack = resolve_stack(requested, config_default)
    dry_run = bool(c.args.get("dry_run", False))
    force = bool(c.args.get("force", False))
    runner = c.args.get("_runner")
    kwargs: dict[str, Any] = {"stack": stack, "dry_run": dry_run, "force": force}
    if runner is not None:
        kwargs["runner"] = runner
    report = provision_host(host, **kwargs)
    return ok_envelope(
        "provision host",
        report.to_dict(),
        host=host_id,
        started_at=started,
        warnings=cfg.warnings,
    )


def _pipeline_run(c: _Ctx) -> dict:
    from ..pipeline import run_pipeline

    started = utc_now_iso()
    path = Path(_req_str(c.args, "path")).expanduser()
    root = Path(c.args["root"]).expanduser() if c.args.get("root") else c.root
    workdir = Path(c.args["workdir"]).expanduser() if c.args.get("workdir") else None
    stop_on_fail = bool(c.args.get("stop_on_fail", True))
    kwargs: dict[str, Any] = {"root": root, "stop_on_fail": stop_on_fail}
    if workdir is not None:
        kwargs["workdir"] = workdir
    if c.args.get("_runner") is not None:
        kwargs["runner"] = c.args["_runner"]
    if not path.is_file():
        raise _bad(f"pipeline file not found: {path}", "path")
    report = run_pipeline(path, **kwargs)
    env = ok_envelope(
        "pipeline run",
        report.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )
    if not report.ok:
        err = DevenvError("partial_state", f"pipeline {report.name!r}: one or more stages failed")
        env["ok"] = False
        env["exit_code"] = err.exit_code
        env["error"] = err.to_dict()
    return env


def _pipeline_status(c: _Ctx) -> dict:
    from ..pipeline import pipeline_status

    started = utc_now_iso()
    name = _req_str(c.args, "name")
    workdir = Path(c.args["workdir"]).expanduser() if c.args.get("workdir") else (c.root / "target" / "devenv")
    data = pipeline_status(name, workdir=workdir)
    return ok_envelope(
        "pipeline status",
        data,
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _opt_path(args: Mapping[str, Any], key: str) -> Path | None:
    raw = args.get(key)
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw:
        raise _bad(f"missing or invalid argument: {key}", key)
    return Path(raw).expanduser()


def _opt_str(args: Mapping[str, Any], key: str) -> str | None:
    raw = args.get(key)
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw:
        raise _bad(f"missing or invalid argument: {key}", key)
    return raw


def _registry_publish(c: _Ctx) -> dict:
    from ..registry import publish

    started = utc_now_iso()
    path = Path(_req_str(c.args, "path")).expanduser()
    if not path.is_file():
        raise _bad(f"source file not found: {path}", "path")
    name = _req_str(c.args, "name")
    version = _req_str(c.args, "version")
    kind = c.args.get("kind") or "file"
    if not isinstance(kind, str) or not kind:
        raise _bad("kind must be a non-empty string", "kind")
    platform = _opt_str(c.args, "platform")
    root = _opt_path(c.args, "root")
    token_env = c.args.get("token_env") or "DEVENV_REGISTRY_TOKEN"
    if not isinstance(token_env, str) or not token_env:
        raise _bad("token_env must be a non-empty string", "token_env")
    backend = c.args.get("backend") or "local"
    if not isinstance(backend, str) or not backend:
        raise _bad("backend must be a non-empty string", "backend")
    base_url = _opt_str(c.args, "base_url")
    kwargs: dict[str, Any] = dict(
        src=path,
        name=name,
        version=version,
        kind=kind,
        platform=platform,
        root=root,
        repo_root=c.root,
        require_token=bool(c.args.get("require_token", False)),
        token_env=token_env,
        environ=_secret_env(c, token_env),
        backend=backend,
        base_url=base_url,
    )
    if c.args.get("_http_client") is not None:
        kwargs["http_client"] = c.args["_http_client"]
    record = publish(**kwargs)
    return ok_envelope(
        "registry publish",
        record.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _registry_pull(c: _Ctx) -> dict:
    from ..registry import pull

    started = utc_now_iso()
    name = _req_str(c.args, "name")
    dest = Path(_req_str(c.args, "dest")).expanduser()
    version = _opt_str(c.args, "version")
    digest = _opt_str(c.args, "digest")
    root = _opt_path(c.args, "root")
    token_env = c.args.get("token_env") or "DEVENV_REGISTRY_TOKEN"
    if not isinstance(token_env, str) or not token_env:
        raise _bad("token_env must be a non-empty string", "token_env")
    backend = c.args.get("backend") or "local"
    if not isinstance(backend, str) or not backend:
        raise _bad("backend must be a non-empty string", "backend")
    base_url = _opt_str(c.args, "base_url")
    kwargs: dict[str, Any] = dict(
        name=name,
        dest=dest,
        version=version,
        digest=digest,
        root=root,
        repo_root=c.root,
        require_token=bool(c.args.get("require_token", False)),
        token_env=token_env,
        environ=_secret_env(c, token_env),
        backend=backend,
        base_url=base_url,
    )
    if c.args.get("_http_client") is not None:
        kwargs["http_client"] = c.args["_http_client"]
    record = pull(**kwargs)
    return ok_envelope(
        "registry pull",
        record.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _build(c: _Ctx) -> dict:
    from ..jobs import run_build

    started = utc_now_iso()
    name = _req_str(c.args, "name")
    version = _req_str(c.args, "version")
    artifact = Path(_req_str(c.args, "artifact")).expanduser()
    command = _opt_str(c.args, "command")
    kind = c.args.get("kind") or "file"
    if not isinstance(kind, str) or not kind:
        raise _bad("kind must be a non-empty string", "kind")
    platform = _opt_str(c.args, "platform")
    data = run_build(
        name=name,
        version=version,
        artifact=artifact,
        command=command,
        kind=kind,
        platform=platform,
        publish=bool(c.args.get("publish", False)),
        dry_run=bool(c.args.get("dry_run", False)),
        root=c.root,
        workdir=c.workdir,
        runner=c.args.get("_runner"),
        registry_root=_opt_path(c.args, "root"),
    )
    return ok_envelope(
        "build",
        data,
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _test(c: _Ctx) -> dict:
    from ..jobs import run_test

    started = utc_now_iso()
    tier = _opt_str(c.args, "tier")
    only = c.args.get("only")
    if only is not None and not isinstance(only, list):
        raise _bad("only must be a list of strings", "only")
    data = run_test(
        root=c.root,
        tier=tier,
        quick=bool(c.args.get("quick", False)),
        only=only,
        runner=c.args.get("_runner"),
    )
    env = ok_envelope(
        "test",
        data,
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )
    if not data.get("passed"):
        err = DevenvError("partial_state", data.get("line") or "test gate failed")
        env["ok"] = False
        env["exit_code"] = err.exit_code
        env["error"] = err.to_dict()
    return env


def _trust_doctor(c: _Ctx) -> dict:
    from ..trust import doctor as trust_doctor

    started = utc_now_iso()
    rep = trust_doctor(which=_which(c), env=_secret_env(c, _SIGNING_ENV))
    warnings = list(c.cfg().warnings) + list(rep.warnings)
    return ok_envelope(
        "trust doctor",
        rep.to_dict(),
        host="local",
        started_at=started,
        warnings=warnings,
    )


def _trust_sign(c: _Ctx) -> dict:
    from ..trust import sign

    started = utc_now_iso()
    digest = _req_str(c.args, "digest")
    scheme = c.args.get("scheme") or "mgtls"
    if not isinstance(scheme, str) or not scheme:
        raise _bad("scheme must be a non-empty string", "scheme")
    record = sign(digest=digest, scheme=scheme, which=_which(c), env=_secret_env(c, _SIGNING_ENV))
    return ok_envelope(
        "trust sign",
        record.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _trust_verify(c: _Ctx) -> dict:
    from ..trust import verify

    started = utc_now_iso()
    digest = _req_str(c.args, "digest")
    scheme = _req_str(c.args, "scheme")
    value = _req_str(c.args, "value")
    valid = verify(digest=digest, scheme=scheme, value=value, which=_which(c),
                   env=_secret_env(c, _SIGNING_ENV))
    return ok_envelope(
        "trust verify",
        {"valid": valid, "digest": digest, "scheme": scheme},
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _lab_catalog(c: _Ctx) -> dict:
    from ..discovery import default_catalog

    started = utc_now_iso()
    base_url = _opt_str(c.args, "base_url")
    snap = default_catalog(base_url=base_url)
    return ok_envelope(
        "lab catalog",
        snap.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


def _lab_catalog_get(c: _Ctx) -> dict:
    from ..discovery import get_entry

    started = utc_now_iso()
    entry_id = _req_str(c.args, "entry_id")
    base_url = _opt_str(c.args, "base_url")
    entry = get_entry(entry_id, base_url=base_url)
    return ok_envelope(
        "lab catalog get",
        entry.to_dict(),
        host="local",
        started_at=started,
        warnings=c.cfg().warnings,
    )


# name -> (envelope command, handler)
COMMANDS: dict[str, tuple[str, Callable[[_Ctx], dict]]] = {
    "hosts.list": ("hosts list", _hosts_list),
    "hosts.probe": ("hosts probe", _hosts_probe),
    "hosts.doctor": ("hosts doctor", _hosts_doctor),
    "targets.list": ("targets list", _targets_list),
    "targets.show": ("targets show", _targets_show),
    "orchestrators.list": ("orchestrators list", _orchestrators_list),
    "guests.list": ("guests list", _guests_list),
    "doctor": ("doctor", _doctor),
    "deploy": ("deploy", _deploy),
    "manage.status": ("manage status", _manage_status),
    "manage.destroy": ("manage destroy", _manage_destroy),
    "provision.host": ("provision host", _provision_host),
    "pipeline.run": ("pipeline run", _pipeline_run),
    "pipeline.status": ("pipeline status", _pipeline_status),
    "registry.publish": ("registry publish", _registry_publish),
    "registry.pull": ("registry pull", _registry_pull),
    "trust.doctor": ("trust doctor", _trust_doctor),
    "trust.sign": ("trust sign", _trust_sign),
    "trust.verify": ("trust verify", _trust_verify),
    "lab.catalog": ("lab catalog", _lab_catalog),
    "lab.catalog_get": ("lab catalog get", _lab_catalog_get),
    "build": ("build", _build),
    "test": ("test", _test),
}


# ---------------------------------------------------------------- entry point
def dispatch(
    cmd: Command,
    *,
    root: Path | None = None,
    local_path: Path | None = None,
    config: Config | None = None,
    workdir: Path | None = None,
    remote: bool = False,
) -> dict:
    """Run *cmd*; always return a schema-valid command envelope dict. Never raises.

    *remote* marks a network caller: gated orchestrators need an opt-in and the OS keychain is off.
    """
    started = utc_now_iso()
    name = getattr(cmd, "name", None)
    label = COMMANDS[name][0] if isinstance(name, str) and name in COMMANDS else (
        str(name).replace(".", " ") if isinstance(name, str) and name else "unknown"
    )
    ctx = _Ctx(Path(root) if root else _REPO_ROOT, Path(local_path) if local_path else None,
               config, Path(workdir) if workdir else None, {}, remote=remote)
    try:
        args = cmd.args if isinstance(cmd.args, Mapping) else {}
        if not isinstance(cmd.args, Mapping):
            raise _bad("args must be a mapping", "args")
        ctx.args = args
        entry = COMMANDS.get(name) if isinstance(name, str) else None
        if entry is None:
            raise _bad(f"unknown command: {name!r}; known: {', '.join(sorted(COMMANDS))}", "name")
        _reject_literal_secrets(args)
        _gate_read_only(ctx, name)
        env = entry[1](ctx)
    except BaseException as exc:  # noqa: BLE001 - dispatch must never raise to surfaces
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        env = error_envelope(label, _map_error(exc), host=ctx.host, started_at=started)
    try:
        validate_envelope(env)
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        env = error_envelope(label, DevenvError("internal", "internal error: invalid envelope"),
                             host="local", started_at=started)
    return env
