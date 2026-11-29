"""docker driver: runs an OCI image as one container via the docker CLI.

Local imperative convenience (beta). For durable, reproducible container
infra, prefer an iacforge Stack and the ``iacforge`` orchestrator driver
(ADR 0001 in ``spec/01-software-dev-environment/adr/``).

All CLI access goes through an injectable ``Runner``. ``dry_run`` never touches
the runner (works with no docker installed / no daemon).
"""

from __future__ import annotations

import json
import re
import shlex
import tempfile
from pathlib import Path
from typing import Any

from .runner import FakeDocker, Runner, RunResult, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    DriverUnavailableError, ExecResult, HostRecord, MissingToolError, OrchestratorError,
    check_config_keys, config_digest, now_rfc3339,
)

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@+-]{0,255}$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SINCE_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z:.+-]{0,63}$")
_ALLOWED_CONFIG = frozenset({"ports", "env", "command", "restart"})
_RESTART = frozenset({"no", "on-failure", "unless-stopped", "always"})

L_CONFIG = "devenv.config_digest"
L_CREATED = "devenv.created_at"
L_ARTIFACT = "devenv.artifact_digest"


def _port(v: Any, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, str)) or not str(v).isdigit() or not (0 < int(v) < 65536):
        raise ConfigError(f"docker: invalid {what} port {v!r}")
    return int(v)


def _image_ref(a: ArtifactRef) -> str:
    if a.kind != "oci_image":
        raise ConfigError(f"docker: artifact kind must be oci_image, got {a.kind!r}")
    ref = a.uri[len("oci://"):] if a.uri and a.uri.startswith("oci://") else f"{a.name}:{a.version}"
    if not _IMAGE_RE.match(ref):
        raise ConfigError(f"docker: invalid image reference {ref!r}")
    return ref


def _container_name(host_id: str, target_id: str) -> str:
    for label, v in (("host_id", host_id), ("target_id", target_id)):
        if not isinstance(v, str) or not _NAME_RE.match(v):
            raise ConfigError(f"docker: invalid {label} {v!r}")
    name = f"devenv-{host_id}-{target_id}"
    if len(name) > 128:
        raise ConfigError("docker: container name too long")
    return name


def _check_name(name: str) -> str:
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise ConfigError(f"docker: invalid container id {name!r}")
    return name


def _validate(config) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "docker")
    ports = {_port(k, "container"): _port(v, "host") for k, v in (config.get("ports") or {}).items()}
    env = dict(config.get("env") or {})
    for k, v in env.items():
        if not isinstance(k, str) or not _ENV_KEY_RE.match(k) or not isinstance(v, str):
            raise ConfigError(f"docker: invalid env entry {k!r}")
    command = config.get("command") or []
    if not isinstance(command, (list, tuple)) or not all(isinstance(c, str) for c in command):
        raise ConfigError("docker: command must be a list of strings")
    restart = config.get("restart", "no")
    if restart not in _RESTART:
        raise ConfigError(f"docker: restart must be one of {sorted(_RESTART)}")
    return {"ports": ports, "env": env, "command": list(command), "restart": restart}


class DockerDriver:
    name = "docker"
    maturity = "beta"
    platforms = frozenset({"linux", "darwin", "windows"})
    required_tools = frozenset({"docker"})
    target_kinds = frozenset({"container"})

    def __init__(self, runner: Runner | None = None) -> None:
        self._runner = runner or SubprocessRunner()

    # -- low level
    def _docker(self, args: list[str], timeout_s: int = 120) -> RunResult:
        if self._runner.which("docker") is None:
            raise MissingToolError("missing_tool: docker not found on PATH")
        try:
            r = self._runner.run(["docker", *args], timeout_s=timeout_s)
        except OSError as e:
            raise DriverUnavailableError(f"docker could not be executed: {e}") from e
        if r.exit_code == 127:
            raise MissingToolError("missing_tool: docker not found on PATH")
        if r.exit_code == 124:
            raise OrchestratorError(f"docker {args[0]} timed out after {timeout_s}s")
        text = (r.stderr + r.stdout).lower()
        if r.exit_code != 0 and ("cannot connect to the docker daemon" in text or "is the docker daemon running" in text):
            raise DriverUnavailableError("docker daemon is not reachable")
        return r

    @staticmethod
    def _gone(r: RunResult) -> bool:
        return "no such" in (r.stderr + r.stdout).lower()

    def _inspect(self, name: str) -> dict | None:
        r = self._docker(["inspect", "--type", "container", name], 30)
        if r.exit_code != 0:
            if self._gone(r):
                return None
            raise OrchestratorError(f"docker inspect failed: {r.stderr.strip()}")
        try:
            return json.loads(r.stdout)[0]
        except (ValueError, IndexError, TypeError) as e:
            raise OrchestratorError(f"unparseable docker inspect output: {e}") from e

    # -- API
    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else (
            {"docker"} if self._runner.which("docker") else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config)
        image = _image_ref(req.artifact)
        name = _container_name(req.host_id, req.target_id)
        cdig = config_digest(req.artifact, {**cfg, "ports": {str(k): v for k, v in cfg["ports"].items()}})
        endpoints = {f"tcp/{c}": f"127.0.0.1:{h}" for c, h in sorted(cfg["ports"].items())}
        created = now_rfc3339()

        def run_args() -> list[str]:
            a = ["run", "-d", "--name", name, "--restart", cfg["restart"],
                 "--label", f"{L_CONFIG}={cdig}", "--label", f"{L_CREATED}={created}",
                 "--label", f"{L_ARTIFACT}={req.artifact.digest}"]
            for c, h in sorted(cfg["ports"].items()):
                a += ["-p", f"127.0.0.1:{h}:{c}"]
            for k, v in sorted(cfg["env"].items()):
                a += ["-e", f"{k}={v}"]
            return a + [image, *cfg["command"]]

        if req.dry_run:
            plan = shlex.join(["docker", *run_args()])
            return DeployResult(
                DeploymentHandle(self.name, req.target_id, req.host_id, name, created),
                endpoints, (f"dry-run: would run: {plan}",))

        existing = self._inspect(name)
        if existing is not None:
            labels = (existing.get("Config") or {}).get("Labels") or {}
            if labels.get(L_CONFIG) == cdig:
                created = labels.get(L_CREATED, created)
                handle = DeploymentHandle(self.name, req.target_id, req.host_id, name, created)
                if (existing.get("State") or {}).get("Status") != "running":
                    r = self._docker(["start", name], 60)
                    if r.exit_code != 0:
                        raise OrchestratorError(f"docker start failed: {r.stderr.strip()}")
                return DeployResult(handle, endpoints, ())
            r = self._docker(["rm", "-f", name], 60)
            if r.exit_code != 0 and not self._gone(r):
                raise OrchestratorError(f"docker rm failed: {r.stderr.strip()}")
        r = self._docker(run_args(), 300)
        if r.exit_code != 0:
            raise OrchestratorError(f"docker run failed: {r.stderr.strip()}")
        return DeployResult(DeploymentHandle(self.name, req.target_id, req.host_id, name, created), endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        name = _check_name(handle.id)
        try:
            info = self._inspect(name)
        except (DriverUnavailableError, MissingToolError) as e:
            return DeploymentStatus("unknown", False, str(e), {"error": e.code})
        if info is None:
            return DeploymentStatus("stopped", False, "container not found", {})
        st = info.get("State") or {}
        s, code = st.get("Status"), st.get("ExitCode", 0)
        health = (st.get("Health") or {}).get("Status")
        if s == "running":
            ok = health in (None, "healthy")
            return DeploymentStatus("running" if ok else "degraded", ok, f"running (health={health})", st)
        table = {"created": ("pending", False), "restarting": ("degraded", False),
                 "paused": ("degraded", False), "dead": ("failed", False)}
        if s == "exited":
            return (DeploymentStatus("stopped", False, "exited 0", st) if code == 0
                    else DeploymentStatus("failed", False, f"exited {code}", st))
        phase, healthy = table.get(s, ("unknown", False))
        return DeploymentStatus(phase, healthy, f"state={s}", st)

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        name = _check_name(handle.id)
        if isinstance(tail, bool) or not isinstance(tail, int) or tail < 0:
            raise ConfigError("tail must be a non-negative int")
        args = ["logs", "--tail", str(tail)]
        if since is not None:
            if not _SINCE_RE.match(since):
                raise ConfigError(f"invalid since value {since!r}")
            args += ["--since", since]
        r = self._docker([*args, name], 60)
        if r.exit_code != 0:
            if self._gone(r):
                return ""
            raise OrchestratorError(f"docker logs failed: {r.stderr.strip()}")
        return r.stdout + r.stderr

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        name = _check_name(handle.id)
        if not argv or not all(isinstance(a, str) for a in argv) or argv[0].startswith("-"):
            raise ConfigError("exec argv must be a non-empty list of strings, argv[0] not an option")
        r = self._docker(["exec", name, *argv], timeout_s)
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        name = _check_name(handle.id)
        try:
            if not force:
                r = self._docker(["stop", "-t", "10", name], 60)
                if r.exit_code != 0 and not self._gone(r):
                    raise OrchestratorError(f"docker stop failed: {r.stderr.strip()}")
                if self._gone(r):
                    return
            r = self._docker(["rm", "-f", name], 60)
            if r.exit_code != 0 and not self._gone(r):
                raise OrchestratorError(f"docker rm failed: {r.stderr.strip()}")
        except (DriverUnavailableError, MissingToolError):
            if not force:
                raise  # cannot prove it is gone; force=True swallows


DRIVER = DockerDriver()


def make_test_driver() -> DockerDriver:
    return DockerDriver(runner=FakeDocker())


def _build_examples() -> list[DeployRequest]:
    wd = Path(tempfile.gettempdir()) / "devenv-docker-examples"
    art = ArtifactRef("oci_image", "example/app", "1.0.0", "sha256:" + "a" * 64,
                      uri="oci://registry.invalid/example/app:1.0.0")
    cfg = {"ports": {"8080": 18080}, "env": {"MODE": "test"}, "command": ["serve"], "restart": "no"}
    return [
        DeployRequest("ex-dry", "localhost", art, cfg, wd, dry_run=True),
        DeployRequest("ex-run", "localhost", art, cfg, wd),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
