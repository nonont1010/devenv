"""proxmox driver (SCAFFOLD): state-only stub.

Live ``pvesh`` wiring (qm clone/create/start, API calls) is future work. Today
every method works offline: ``deploy`` records desired state under
``<workdir>/proxmox/<target_id>/state.json`` and never invokes ``pvesh``;
``exec`` only records the request. ``doctor`` still reports a missing ``pvesh``
normally so operators know live use is not possible on that host.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .runner import FakeRunner, Runner, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    ExecResult, HostRecord, PathConfinementError, check_config_keys, config_digest, now_rfc3339,
)

_SUBDIR = "proxmox"
_MARKER = "state.json"
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,62}$")
_ALLOWED_CONFIG = frozenset({"vmid", "node", "cores", "memory_mb"})
_SCAFFOLD_WARNING = "proxmox is a scaffold: state-only, live pvesh wiring is not implemented"


def _validate(config) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "proxmox")
    out: dict[str, Any] = {}
    for key, lo in (("vmid", 100), ("cores", 1), ("memory_mb", 16)):
        v = config.get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < lo):
            raise ConfigError(f"proxmox: {key} must be an integer >= {lo}, got {v!r}")
        out[key] = v
    node = config.get("node")
    if node is not None and (not isinstance(node, str) or not _NODE_RE.match(node)):
        raise ConfigError(f"proxmox: invalid node {node!r}")
    out["node"] = node
    return out


class ProxmoxDriver:
    name = "proxmox"
    maturity = "scaffold"
    platforms = frozenset({"linux"})
    required_tools = frozenset({"pvesh"})
    target_kinds = frozenset({"vm"})

    def __init__(self, runner: Runner | None = None) -> None:
        self._runner = runner or SubprocessRunner()

    # -- helpers
    def _root(self, workdir: Path, target_id: str) -> Path:
        if not isinstance(target_id, str) or not _TARGET_RE.match(target_id) or target_id.endswith("."):
            raise PathConfinementError(f"invalid target_id: {target_id!r}")
        return Path(workdir).resolve() / _SUBDIR / target_id

    def _handle_root(self, handle: DeploymentHandle) -> Path | None:
        root = Path(handle.id)
        if not root.is_absolute() or ".." in root.parts:
            raise PathConfinementError(f"invalid handle id: {handle.id!r}")
        if root.name != handle.target_id or root.parent.name != _SUBDIR:
            raise PathConfinementError(f"handle id does not look like a proxmox deployment: {handle.id!r}")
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

    # -- API
    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else ({"pvesh"} if self._runner.which("pvesh") else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config)
        root = self._root(req.workdir, req.target_id)
        cdig = config_digest(req.artifact, cfg)
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created)
        endpoints = {"state": str(root / _MARKER)}
        warnings = [_SCAFFOLD_WARNING]

        if req.dry_run:
            warnings.append("dry-run: already up to date" if prior.get("config_digest") == cdig
                            else "dry-run: would record vm state (no pvesh calls)")
            return DeployResult(handle, endpoints, tuple(warnings))
        if prior.get("config_digest") == cdig:
            return DeployResult(handle, endpoints, tuple(warnings))

        root.mkdir(parents=True, exist_ok=True)
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            "scaffold": True, **cfg,
        }, sort_keys=True))
        self._log(root, f"recorded vm {req.artifact.name}@{req.artifact.digest} (scaffold, no pvesh)")
        return DeployResult(handle, endpoints, tuple(warnings))

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        return DeploymentStatus("unknown", False, "scaffold: state recorded, no VM created or checked", self._load(root))

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        if isinstance(tail, bool) or not isinstance(tail, int) or tail < 0:
            raise ConfigError("tail must be a non-negative int")
        root = self._handle_root(handle)
        if root is None or not (root / "events.log").exists():
            return ""
        lines = (root / "events.log").read_text().splitlines()
        if since:
            lines = [ln for ln in lines if ln.split(" ", 1)[0] >= since]
        picked = lines[-tail:] if tail > 0 else []
        return "\n".join(picked) + "\n" if picked else ""

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ConfigError("exec argv must be a non-empty list of strings")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        self._log(root, f"exec recorded (not executed): {argv[0]}")
        return ExecResult(0, "", "scaffold: exec recorded only, not executed")

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        shutil.rmtree(root, ignore_errors=force)


DRIVER = ProxmoxDriver()


def make_test_driver() -> ProxmoxDriver:
    return ProxmoxDriver(runner=FakeRunner(tools=set()))


def _build_examples() -> list[DeployRequest]:
    wd = Path(tempfile.mkdtemp(prefix="devenv-proxmox-ex-"))
    atexit.register(shutil.rmtree, wd, ignore_errors=True)
    art = ArtifactRef("vm_image", "linux-base", "1.0.0", "sha256:" + "d" * 64,
                      uri="https://registry.invalid/example/linux-base.qcow2")
    cfg = {"cores": 2, "memory_mb": 2048}
    return [
        DeployRequest("ex-dry", "localhost", art, cfg, wd, dry_run=True),
        DeployRequest("ex-run", "localhost", art, cfg, wd),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
