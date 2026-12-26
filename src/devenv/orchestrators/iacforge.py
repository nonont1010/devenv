"""iacforge driver: declarative ``Stack`` passthrough via the ``iacforge`` CLI.

Boundary: spec ``01-software-dev-environment/adr/0001-iacforge-boundary.md``.
devenv must not grow a second plan/apply engine; durable declarative infra
belongs in iacforge. This driver only forwards subprocess calls.

Implemented: ``deploy`` (apply), ``destroy``. Not yet: ``plan``, stack
``outputs``, ``import`` (see ADR follow-ups).

Layout under ``<workdir>/iacforge/<target_id>/``::

    state.json   marker + digests
    events.log   append-only log returned by ``logs``

Config keys: ``stack``, ``engine``, ``yes``. The provider is set in the stack file.

Binary: ``DEVENV_IACFORGE_ROOT`` if set, else ``iacforge`` on PATH.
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

_SUBDIR = "iacforge"
_MARKER = "state.json"
_ENV_ROOT = "DEVENV_IACFORGE_ROOT"
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ALLOWED_CONFIG = frozenset({"stack", "engine", "yes"})
_ARTIFACT_KINDS = frozenset({"file", "task"})


def _optional_str(config: dict[str, Any], key: str) -> str | None:
    v = config.get(key)
    if v is None:
        return None
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f"iacforge: {key} must be a non-empty string")
    return v.strip()


def _stack_path(config: dict[str, Any], workdir: Path) -> Path:
    raw = config.get("stack")
    if not isinstance(raw, str) or not raw.strip():
        raise ConfigError("iacforge: config.stack is required")
    p = Path(raw.strip())
    if not p.is_absolute():
        p = (workdir / p).resolve()
    else:
        p = p.resolve()
    return p


def _validate(config: dict[str, Any], artifact: ArtifactRef, workdir: Path, *, dry_run: bool) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "iacforge")
    if artifact.kind not in _ARTIFACT_KINDS:
        raise ConfigError(
            f"iacforge: artifact kind must be one of {sorted(_ARTIFACT_KINDS)}, got {artifact.kind!r}")
    yes = config.get("yes", True)
    if not isinstance(yes, bool):
        raise ConfigError("iacforge: yes must be a boolean")
    stack = _stack_path(config, workdir)
    if stack.name.startswith("-"):
        raise ConfigError(f"iacforge: stack file name must not start with '-': {stack.name!r}")
    if not dry_run and not stack.is_file():
        raise ConfigError(f"iacforge: stack file not found: {stack}")
    return {
        "stack": str(stack),
        "engine": _optional_str(config, "engine"),
        "yes": yes,
    }


def _apply_argv(binary: str, cfg: dict[str, Any]) -> list[str]:
    stack = Path(cfg["stack"])
    args = [binary, "apply"]
    if cfg["yes"]:
        args.append("--yes")
    if cfg.get("engine"):
        args += ["--engine", cfg["engine"]]
    args.append(stack.name)
    return args


def _destroy_argv(binary: str, cfg: dict[str, Any]) -> list[str]:
    stack = Path(cfg["stack"])
    args = [binary, "destroy"]
    if cfg["yes"]:
        args.append("--yes")
    if cfg.get("engine"):  # state is per engine: destroy must use the one that applied
        args += ["--engine", cfg["engine"]]
    args.append(stack.name)
    return args


class IacforgeDriver:
    name = "iacforge"
    maturity = "beta"
    platforms = frozenset({"linux", "darwin", "windows"})
    required_tools = frozenset({"iacforge"})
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
            raise PathConfinementError(f"handle id does not look like an iacforge deployment: {handle.id!r}")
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
        found = self._runner.which("iacforge")
        if found is None:
            raise MissingToolError("missing_tool: iacforge not found on PATH")
        return found

    def _tool_available(self) -> bool:
        return bool(os.environ.get(_ENV_ROOT) or self._runner.which("iacforge"))

    def _iacforge(self, argv: list[str], timeout_s: int = 1800, *, cwd: Path | None = None) -> RunResult:
        try:
            r = self._runner.run(argv, timeout_s=timeout_s, cwd=cwd)
        except OSError as e:
            raise DriverUnavailableError(f"iacforge could not be executed: {e}") from e
        if r.exit_code == 127:
            raise MissingToolError("missing_tool: iacforge not found on PATH")
        if r.exit_code == 124:
            raise OrchestratorError(f"iacforge timed out after {timeout_s}s")
        return r

    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else ({"iacforge"} if self._tool_available() else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config, req.artifact, req.workdir, dry_run=req.dry_run)
        root = self._root(req.workdir, req.target_id)
        stack = Path(cfg["stack"])
        cdig = config_digest(req.artifact, cfg)
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created)
        endpoints = {"stack": cfg["stack"]}
        up_to_date = prior.get("config_digest") == cdig

        if req.dry_run:
            if up_to_date:
                return DeployResult(handle, endpoints, ("dry-run: already up to date",))
            bin_hint = os.environ.get(_ENV_ROOT) or "iacforge"
            plan = shlex.join(_apply_argv(bin_hint, cfg))
            return DeployResult(handle, endpoints, (f"dry-run: would run (cwd={stack.parent}): {plan}",))
        if up_to_date:
            return DeployResult(handle, endpoints, ())
        if prior and (prior.get("stack"), prior.get("engine")) != (cfg["stack"], cfg["engine"]):
            raise ConfigError(
                "iacforge: stack path or engine changed; destroy the existing deployment first "
                f"(applied: {prior.get('stack')})")

        argv = _apply_argv(self._binary(), cfg)
        r = self._iacforge(argv, 3600, cwd=stack.parent)
        if r.exit_code != 0:
            raise OrchestratorError(f"iacforge apply failed: {(r.stderr or r.stdout).strip()}")

        root.mkdir(parents=True, exist_ok=True)
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            **{k: v for k, v in cfg.items() if v is not None},
        }, sort_keys=True))
        self._log(root, f"applied stack {stack.name}")
        return DeployResult(handle, endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        return DeploymentStatus("unknown", False, "stack applied; live resources are not checked",
                                self._load(root))

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        if isinstance(tail, bool) or not isinstance(tail, int) or tail < 0:
            raise ConfigError("tail must be a non-negative int")
        root = self._handle_root(handle)
        if root is None:
            return ""
        log = root / "events.log"
        if log.is_file():
            lines = log.read_text().splitlines()
            if since:
                lines = [ln for ln in lines if ln.split(" ", 1)[0] >= since]
            picked = lines[-tail:] if tail > 0 else []
            return "\n".join(picked) + "\n" if picked else ""
        try:
            st = self._load(root)
            if stack := st.get("stack"):
                bin_path = self._binary()
                stack_p = Path(stack)
                r = self._iacforge([bin_path, "outputs", *(["--engine", st["engine"]] if st.get("engine") else []), stack_p.name], 120, cwd=stack_p.parent)
                if r.exit_code == 0:
                    return r.stdout + r.stderr
        except (MissingToolError, DriverUnavailableError):
            pass
        return ""

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        if not argv or not all(isinstance(a, str) for a in argv) or argv[0].startswith("-"):
            raise ConfigError("exec argv must be a non-empty list of strings, argv[0] not an option")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        stack = self._load(root).get("stack")
        cwd = Path(stack).parent if stack else root
        r = self._runner.run(argv, timeout_s=timeout_s, cwd=cwd)
        self._log(root, f"exec rc={r.exit_code}: {argv[0]}")
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        st = self._load(root)
        try:
            if st.get("stack"):
                argv = _destroy_argv(self._binary(), st)
                stack = Path(st["stack"])
                r = self._iacforge(argv, 600, cwd=stack.parent)
                if r.exit_code != 0 and not force:  # never guess "already gone": infra may remain
                    raise OrchestratorError(f"iacforge destroy failed: {r.stderr.strip()}")
        except (DriverUnavailableError, MissingToolError):
            if not force:
                raise
        shutil.rmtree(root, ignore_errors=force)


DRIVER = IacforgeDriver()
DEPLOYED_STATUS = ("unknown", False)  # iacforge has no live status command


def make_test_driver() -> IacforgeDriver:
    return IacforgeDriver(runner=FakeRunner(tools={"iacforge"}))


def _build_examples() -> list[DeployRequest]:
    base = Path(tempfile.mkdtemp(prefix="devenv-iacforge-ex-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    stack_dir = base / "stacks"
    stack_dir.mkdir()
    stack_file = stack_dir / "stack.yaml"
    stack_file.write_text("apiVersion: iacforge/v1\nkind: Stack\nmetadata:\n  name: example\n")
    wd = base / "work"
    wd.mkdir()
    digest = "sha256:" + "a" * 64
    art = ArtifactRef("file", "stack", "1.0.0", digest)
    cfg = {"stack": str(stack_file)}
    return [
        DeployRequest("ex-dry", "localhost", art, cfg, wd, dry_run=True),
        DeployRequest("ex-run", "localhost", art, {**cfg, "engine": "opentofu"}, wd),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()