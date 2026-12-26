"""tart driver: macOS VMs via the ``tart`` CLI (clone + set).

Layout under ``<workdir>/tart/<target_id>/``::

    state.json   marker + digests (presence == deployed)
    events.log   append-only log returned by ``logs``

All CLI access goes through an injectable ``Runner``. ``dry_run`` never touches
the runner or the filesystem.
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

from .runner import FakeRunner, Runner, RunResult, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    DriverUnavailableError, ExecResult, HostRecord, MissingToolError, OrchestratorError,
    PathConfinementError, check_config_keys, config_digest, now_rfc3339,
)

_SUBDIR = "tart"
_MARKER = "state.json"
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_VM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@+-]{0,255}$")
_ALLOWED_CONFIG = frozenset({"vm_name", "image", "ram_mb", "vcpus", "force"})
_VM_ARTIFACT_KINDS = frozenset({"vm_image", "file"})


def _pos_int(cfg, key: str) -> int | None:
    v = cfg.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise ConfigError(f"tart: {key} must be a positive integer, got {v!r}")
    return v


def _validate(config, artifact: ArtifactRef) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "tart")
    vm = config.get("vm_name")
    if not isinstance(vm, str) or not _VM_RE.match(vm):
        raise ConfigError(f"tart: config.vm_name is required and must match {_VM_RE.pattern}")
    if artifact.kind not in _VM_ARTIFACT_KINDS:
        raise ConfigError(f"tart: artifact kind must be one of {sorted(_VM_ARTIFACT_KINDS)}, got {artifact.kind!r}")
    image = config.get("image")
    if image is None:
        uri = artifact.uri or ""
        image = uri[len("oci://"):] if uri.startswith("oci://") else f"{artifact.name}:{artifact.version}"
    if not isinstance(image, str) or not _IMAGE_RE.match(image):
        raise ConfigError(f"tart: invalid image reference {image!r}")
    force = config.get("force", False)
    if not isinstance(force, bool):
        raise ConfigError("tart: force must be a boolean")
    return {"vm_name": vm, "image": image, "ram_mb": _pos_int(config, "ram_mb"),
            "vcpus": _pos_int(config, "vcpus"), "force": force}


class TartDriver:
    name = "tart"
    maturity = "beta"
    platforms = frozenset({"darwin"})
    required_tools = frozenset({"tart"})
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
            raise PathConfinementError(f"handle id does not look like a tart deployment: {handle.id!r}")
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

    def _tart(self, args: list[str], timeout_s: int = 600) -> RunResult:
        if self._runner.which("tart") is None:
            raise MissingToolError("missing_tool: tart not found on PATH")
        try:
            r = self._runner.run(["tart", *args], timeout_s=timeout_s)
        except OSError as e:
            raise DriverUnavailableError(f"tart could not be executed: {e}") from e
        if r.exit_code == 127:
            raise MissingToolError("missing_tool: tart not found on PATH")
        if r.exit_code == 124:
            raise OrchestratorError(f"tart {args[0]} timed out after {timeout_s}s")
        return r

    def _remove_vm(self, vm: str, *, force: bool = False) -> None:
        self._tart(["stop", vm], 60)  # not running / unknown is fine
        r = self._tart(["delete", vm], 120)
        out = (r.stderr + r.stdout).lower()
        if r.exit_code != 0 and "does not exist" not in out and "no such" not in out and not force:
            raise OrchestratorError(f"tart delete failed: {r.stderr.strip()}")

    # -- API
    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else ({"tart"} if self._runner.which("tart") else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config, req.artifact)
        root = self._root(req.workdir, req.target_id)
        # ``force`` is an action flag, not desired state: keep it out of the digest.
        cdig = config_digest(req.artifact, {k: v for k, v in cfg.items() if k != "force"})
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created)
        endpoints = {"vm": cfg["vm_name"]}
        up_to_date = prior.get("config_digest") == cdig

        clone = ["clone", cfg["image"], cfg["vm_name"]]
        sets = ["set", cfg["vm_name"]]
        if cfg["vcpus"]:
            sets += ["--cpu", str(cfg["vcpus"])]
        if cfg["ram_mb"]:
            sets += ["--memory", str(cfg["ram_mb"])]

        if req.dry_run:
            if up_to_date:
                return DeployResult(handle, endpoints, ("dry-run: already up to date",))
            plan = ["tart " + " ".join(clone)] + (["tart " + " ".join(sets)] if len(sets) > 2 else [])
            return DeployResult(handle, endpoints, (f"dry-run: would run: {'; '.join(plan)}",))
        if up_to_date:
            return DeployResult(handle, endpoints, ())

        if prior and prior.get("vm_name"):  # config changed: replace the old VM
            self._remove_vm(prior["vm_name"])
            # the old VM is gone: a failed clone below must not leave state claiming it is deployed
            shutil.rmtree(root)  # not just the marker: status/destroy refuse an unmarked dir
        elif cfg["force"]:
            self._tart(["delete", cfg["vm_name"]], 120)  # failure (no such VM) is fine
        r = self._tart(clone, 1800)
        if r.exit_code != 0:
            raise OrchestratorError(f"tart clone failed: {r.stderr.strip()}")
        if len(sets) > 2:
            r = self._tart(sets, 60)
            if r.exit_code != 0:
                self._tart(["delete", cfg["vm_name"]], 120)  # else the next clone hits "already exists"
                raise OrchestratorError(f"tart set failed: {r.stderr.strip()}")

        root.mkdir(parents=True, exist_ok=True)
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            "vm_name": cfg["vm_name"], "image": cfg["image"],
            "ram_mb": cfg["ram_mb"], "vcpus": cfg["vcpus"],
        }, sort_keys=True))
        self._log(root, f"deployed vm {cfg['vm_name']} from {cfg['image']}")
        return DeployResult(handle, endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        st = self._load(root)
        try:
            r = self._tart(["list", "--format", "json"], 60)
            if r.exit_code != 0:
                return DeploymentStatus("unknown", False, f"tart list failed: {r.stderr.strip()}", st)
            vm = next((v for v in json.loads(r.stdout)
                       if v.get("Name") == st.get("vm_name") and v.get("Source") == "local"), None)
        except (OrchestratorError, ValueError, TypeError, AttributeError) as e:
            return DeploymentStatus("unknown", False, f"cannot check VM: {e}", st)
        if vm is None:
            return DeploymentStatus("failed", False, "VM not found", st)
        state = vm.get("State") or ("running" if vm.get("Running") else "stopped")
        if state == "running":
            return DeploymentStatus("running", True, "vm running", st)
        return DeploymentStatus("stopped", False, f"vm {state}", st)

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
        if not argv or not all(isinstance(a, str) for a in argv) or argv[0].startswith("-"):
            raise ConfigError("exec argv must be a non-empty list of strings, argv[0] not an option")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        vm = self._load(root).get("vm_name")
        if not vm:
            return ExecResult(1, "", "state has no vm_name")
        r = self._tart(["exec", vm, *argv], timeout_s)
        self._log(root, f"exec rc={r.exit_code}: {argv[0]}")
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        vm = self._load(root).get("vm_name")
        try:
            if vm:
                self._remove_vm(vm, force=force)
        except (DriverUnavailableError, MissingToolError):
            if not force:
                raise  # cannot prove the VM is gone; force=True swallows
        shutil.rmtree(root, ignore_errors=force)


DRIVER = TartDriver()


def _fake_tart(argv: list[str]) -> RunResult:
    if argv[1:2] == ["list"]:
        vm = {"Name": "devenv-example", "Source": "local", "State": "running"}
        return RunResult(0, json.dumps([vm]), "")
    return RunResult(0, "ok", "")


def make_test_driver() -> TartDriver:
    return TartDriver(runner=FakeRunner(_fake_tart, tools={"tart"}))


def _build_examples() -> list[DeployRequest]:
    wd = Path(tempfile.mkdtemp(prefix="devenv-tart-ex-"))
    atexit.register(shutil.rmtree, wd, ignore_errors=True)
    art = ArtifactRef("vm_image", "macos-base", "1.0.0", "sha256:" + "b" * 64,
                      uri="oci://registry.invalid/example/macos-base:1.0.0")
    cfg = {"vm_name": "devenv-example", "ram_mb": 4096, "vcpus": 2}
    return [
        DeployRequest("ex-dry", "localhost", art, cfg, wd, dry_run=True),
        DeployRequest("ex-run", "localhost", art, cfg, wd),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
