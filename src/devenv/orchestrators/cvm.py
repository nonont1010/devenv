"""cvm driver: agent sandboxes via the ``cvm`` CLI (passthrough).

Layout under ``<workdir>/cvm/<target_id>/``::

    state.json   marker + digests
    events.log   append-only log returned by ``logs``

Binary: ``DEVENV_CVM_ROOT`` if set, else ``cvm`` on PATH (injectable ``Runner``).
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shlex
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .runner import FakeRunner, Runner, RunResult, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    DriverUnavailableError, ExecResult, HostRecord, MissingToolError, OrchestratorError,
    PathConfinementError, check_config_keys, config_digest, now_rfc3339,
)

_SUBDIR = "cvm"
_MARKER = "state.json"
_ENV_ROOT = "DEVENV_CVM_ROOT"
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ALLOWED_CONFIG = frozenset({"task", "backend", "agent", "keep", "dir", "budget", "os"})
_ARTIFACT_KINDS = frozenset({"task", "file"})
_OS = frozenset({"linux", "macos"})


def _optional_str(config: dict[str, Any], key: str) -> str | None:
    v = config.get(key)
    if v is None:
        return None
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f"cvm: {key} must be a non-empty string")
    return v.strip()


def _resolve_task(config: dict[str, Any], artifact: ArtifactRef, *, dry_run: bool) -> str | None:
    task = config.get("task")
    if task is not None:
        if not isinstance(task, str) or not task.strip():
            raise ConfigError("cvm: task must be a non-empty string")
        return task.strip()
    if artifact.kind == "task":
        if not isinstance(artifact.name, str) or not artifact.name.strip():
            raise ConfigError("cvm: artifact name required for kind task")
        return artifact.name.strip()
    if dry_run:
        return None
    raise ConfigError("cvm: config.task is required (or use artifact kind task)")


def _validate(config: dict[str, Any], artifact: ArtifactRef, *, dry_run: bool) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "cvm")
    if artifact.kind not in _ARTIFACT_KINDS:
        raise ConfigError(f"cvm: artifact kind must be one of {sorted(_ARTIFACT_KINDS)}, got {artifact.kind!r}")
    task = _resolve_task(config, artifact, dry_run=dry_run)
    keep = config.get("keep", False)
    if not isinstance(keep, bool):
        raise ConfigError("cvm: keep must be a boolean")
    os_name = config.get("os")
    if os_name is not None and (not isinstance(os_name, str) or os_name not in _OS):
        raise ConfigError(f"cvm: os must be one of {sorted(_OS)}")
    workdir = _optional_str(config, "dir")
    if workdir is not None and (".." in Path(workdir).parts or workdir.startswith("/")):
        raise PathConfinementError(f"cvm: dir must be a relative path segment: {workdir!r}")
    return {
        "task": task,
        "backend": _optional_str(config, "backend"),
        "agent": _optional_str(config, "agent"),
        "keep": keep,
        "dir": workdir,
        "budget": _optional_str(config, "budget"),
        "os": os_name,
    }


def _argv(binary: str, cfg: dict[str, Any]) -> list[str]:
    # one-shot form ``cvm [OPTIONS] -- TASK``; ``cvm run`` means "run inside a named VM"
    args = [binary]
    for flag, key in (("--backend", "backend"), ("--agent", "agent"), ("--budget", "budget"), ("--os", "os")):
        if cfg.get(key):
            args += [flag, cfg[key]]
    if cfg.get("dir"):
        args += ["--dir", cfg["dir"]]
    if cfg.get("keep"):
        args.append("--keep")
    if cfg["task"]:
        args += ["--", cfg["task"]]  # "--": a task is never read as an option or subcommand
    return args


class CvmDriver:
    name = "cvm"
    maturity = "beta"
    platforms = frozenset({"linux", "darwin"})
    required_tools = frozenset({"cvm"})
    target_kinds = frozenset({"orchestrator_ext"})

    def __init__(self, runner: Runner | None = None) -> None:
        self._runner = runner or SubprocessRunner()

    def _root(self, workdir: Path, target_id: str) -> Path:
        if not isinstance(target_id, str) or not _TARGET_RE.match(target_id) or target_id.endswith("."):
            raise PathConfinementError(f"invalid target_id: {target_id!r}")
        return Path(workdir).resolve() / _SUBDIR / target_id

    def _handle_root(self, handle: DeploymentHandle) -> Path | None:
        root = Path(handle.id)
        if not root.is_absolute() or ".." in root.parts:
            raise PathConfinementError(f"invalid handle id: {handle.id!r}")
        if root.name != handle.target_id or root.parent.name != _SUBDIR:
            raise PathConfinementError(f"handle id does not look like a cvm deployment: {handle.id!r}")
        if not os.path.lexists(root):
            return None
        if root.is_symlink() or not (root / _MARKER).is_file():
            raise PathConfinementError(f"refusing to touch unmarked path: {handle.id!r}")
        return root

    @staticmethod
    def _load(root: Path) -> dict:
        try:
            return json.loads((root / _MARKER).read_text())
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _log(root: Path, msg: str) -> None:
        with (root / "events.log").open("a") as f:
            f.write(f"{now_rfc3339()} {msg}\n")

    def _binary(self) -> str:
        if root := os.environ.get(_ENV_ROOT):
            return root
        found = self._runner.which("cvm")
        if found is None:
            raise MissingToolError("missing_tool: cvm not found on PATH")
        return found

    def _tool_available(self) -> bool:
        return bool(os.environ.get(_ENV_ROOT) or self._runner.which("cvm"))

    def _cvm(self, argv: list[str], timeout_s: int = 600, *, cwd: Path | None = None) -> RunResult:
        try:
            r = self._runner.run(argv, timeout_s=timeout_s, cwd=cwd)
        except OSError as e:
            raise DriverUnavailableError(f"cvm could not be executed: {e}") from e
        if r.exit_code == 127:
            raise MissingToolError("missing_tool: cvm not found on PATH")
        if r.exit_code == 124:
            raise OrchestratorError(f"cvm timed out after {timeout_s}s")
        return r

    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else ({"cvm"} if self._tool_available() else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config, req.artifact, dry_run=req.dry_run)
        root = self._root(req.workdir, req.target_id)
        cdig = config_digest(req.artifact, {k: v for k, v in cfg.items() if v is not None})
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created)
        endpoints: dict[str, str] = {}
        if cfg["task"]:
            endpoints["sandbox"] = cfg["task"]
        up_to_date = prior.get("config_digest") == cdig

        if req.dry_run:
            if up_to_date:
                return DeployResult(handle, endpoints, ("dry-run: already up to date",))
            bin_hint = os.environ.get(_ENV_ROOT) or "cvm"
            plan = shlex.join(_argv(bin_hint, cfg))
            return DeployResult(handle, endpoints, (f"dry-run: would run: {plan}",))
        if up_to_date:
            return DeployResult(handle, endpoints, ())

        argv = _argv(self._binary(), cfg)
        r = self._cvm(argv, 1800)
        if r.exit_code != 0:
            raise OrchestratorError(f"cvm run failed: {(r.stderr or r.stdout).strip()}")

        root.mkdir(parents=True, exist_ok=True)
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            **{k: v for k, v in cfg.items() if v is not None},
        }, sort_keys=True))
        self._log(root, f"deployed sandbox task={cfg['task']!r}")
        return DeployResult(handle, endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        # ``cvm -- TASK`` runs to completion inside deploy, so there is nothing left running
        return DeploymentStatus("stopped", True, "task completed", self._load(root))

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        if isinstance(tail, bool) or not isinstance(tail, int) or tail < 0:
            raise ConfigError("tail must be a non-negative int")
        root = self._handle_root(handle)
        if root is None:
            return ""
        log = root / "events.log"
        if not log.is_file():
            return ""  # no CLI fallback: ``cvm logs`` would start an agent with the task "logs"
        lines = log.read_text().splitlines()
        if since:
            lines = [ln for ln in lines if ln.split(" ", 1)[0] >= since]
        picked = lines[-tail:] if tail > 0 else []
        return "\n".join(picked) + "\n" if picked else ""

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        if not argv or not all(isinstance(a, str) for a in argv) or argv[0].startswith("-"):
            raise ConfigError("exec argv must be a non-empty list of strings, argv[0] not an option")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        r = self._runner.run(argv, timeout_s=timeout_s, cwd=root)
        self._log(root, f"exec rc={r.exit_code}: {argv[0]}")
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        shutil.rmtree(root, ignore_errors=force)


DRIVER = CvmDriver()
DEPLOYED_STATUS = ("stopped", True)  # a one-shot task


def make_test_driver() -> CvmDriver:
    return CvmDriver(runner=FakeRunner(tools={"cvm"}))


def _build_examples() -> list[DeployRequest]:
    wd = Path(tempfile.mkdtemp(prefix="devenv-cvm-ex-"))
    atexit.register(shutil.rmtree, wd, ignore_errors=True)
    digest = "sha256:" + "a" * 64
    return [
        DeployRequest(
            "ex-dry", "localhost",
            ArtifactRef("file", "agent-pack", "1.0.0", digest, uri="file:///tmp/example/pack.tgz"),
            {"task": "smoke-agent"}, wd, dry_run=True,
        ),
        DeployRequest(
            "ex-run", "localhost",
            ArtifactRef("task", "smoke-agent", "1.0.0", digest),
            {"backend": "local", "keep": True},
            wd,
        ),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()