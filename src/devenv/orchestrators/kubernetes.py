"""kubernetes driver: one Deployment (or a manifest) applied via ``kubectl``.

Layout under ``<workdir>/kubernetes/<target_id>/``::

    state.json   marker + digests (presence == deployed)
    events.log   append-only log (fallback for ``logs``)

Credentials: the kubeconfig is taken ONLY from the ``DEVENV_KUBECONFIG`` env
var (a path) and handed to kubectl as ``KUBECONFIG``. ``config.context`` picks a
kubeconfig context; it is recorded in state so status/logs/exec/destroy reach
the same cluster. Nothing credential-like is
ever written to state or logs. All CLI access goes through an injectable
``Runner``; ``dry_run`` never touches the runner or the filesystem.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .runner import FakeRunner, Runner, RunResult, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    DriverUnavailableError, ExecResult, HostRecord, MissingToolError, OrchestratorError,
    PathConfinementError, check_config_keys, config_digest, now_rfc3339,
)

KUBECONFIG_ENV = "DEVENV_KUBECONFIG"
_SUBDIR = "kubernetes"
_MARKER = "state.json"
_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DNS_RE = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@+-]{0,255}$")
_SINCE_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z:.+-]{0,63}$")
_CONTEXT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@:/-]{0,252}$")
_ALLOWED_CONFIG = frozenset({"namespace", "name", "image", "replicas", "manifest", "context"})


def _dns(v: Any, what: str) -> str:
    if not isinstance(v, str) or not _DNS_RE.match(v):
        raise ConfigError(f"kubernetes: invalid {what} {v!r} (DNS-1123 label required)")
    return v


def _manifest_rel(v: Any) -> str:
    if not isinstance(v, str) or not v or "\0" in v or "\\" in v:
        raise ConfigError("kubernetes: manifest must be a non-empty relative path string")
    if PurePosixPath(v).is_absolute() or any(p in ("..", ".", "") for p in v.split("/")):
        raise PathConfinementError(f"manifest must be relative without '.', '..': {v!r}")
    return v


def _context(v: Any) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str) or not _CONTEXT_RE.match(v):
        raise ConfigError(f"kubernetes: invalid context {v!r}")
    return v


def _image_of(config, artifact: ArtifactRef) -> str | None:
    image = config.get("image")
    if image is None and artifact.kind == "oci_image":
        uri = artifact.uri or ""
        image = uri[len("oci://"):] if uri.startswith("oci://") else f"{artifact.name}:{artifact.version}"
    if image is not None and (not isinstance(image, str) or not _IMAGE_RE.match(image)):
        raise ConfigError(f"kubernetes: invalid image reference {image!r}")
    return image


def _validate(config, artifact: ArtifactRef, target_id: str) -> dict[str, Any]:
    check_config_keys(config, _ALLOWED_CONFIG, "kubernetes")
    ns = _dns(config.get("namespace", "default"), "namespace")
    name = _dns(config.get("name", target_id), "name")
    replicas = config.get("replicas", 1)
    if isinstance(replicas, bool) or not isinstance(replicas, int) or replicas < 0:
        raise ConfigError("kubernetes: replicas must be a non-negative integer")
    manifest = _manifest_rel(config["manifest"]) if config.get("manifest") is not None else None
    image = _image_of(config, artifact)
    if manifest is None and image is None:
        raise ConfigError("kubernetes: need config.image, config.manifest, or an oci_image artifact")
    out = {"namespace": ns, "name": name, "image": image, "replicas": replicas, "manifest": manifest}
    context = _context(config.get("context"))
    if context is not None:
        out["context"] = context
    return out


class KubernetesDriver:
    name = "kubernetes"
    maturity = "beta"
    platforms = frozenset({"linux", "darwin"})
    required_tools = frozenset({"kubectl"})
    target_kinds = frozenset({"kubernetes"})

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
            raise PathConfinementError(f"handle id does not look like a kubernetes deployment: {handle.id!r}")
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

    @staticmethod
    def _env() -> Mapping[str, str] | None:
        kc = os.environ.get(KUBECONFIG_ENV)
        if not kc:
            return None
        if "\0" in kc:
            raise ConfigError(f"kubernetes: invalid {KUBECONFIG_ENV}")
        return {**os.environ, "KUBECONFIG": kc}

    def _kubectl(self, args: list[str], timeout_s: int = 120, context: str | None = None) -> RunResult:
        if self._runner.which("kubectl") is None:
            raise MissingToolError("missing_tool: kubectl not found on PATH")
        ctx = [f"--context={context}"] if context else []
        try:
            r = self._runner.run(["kubectl", *ctx, *args], timeout_s=timeout_s, env=self._env())
        except OSError as e:
            raise DriverUnavailableError(f"kubectl could not be executed: {e}") from e
        if r.exit_code == 127:
            raise MissingToolError("missing_tool: kubectl not found on PATH")
        if r.exit_code == 124:
            raise OrchestratorError(f"kubectl {args[0]} timed out after {timeout_s}s")
        return r

    @staticmethod
    def _manifest_path(workdir: Path, rel: str) -> Path:
        base = Path(workdir).resolve()
        p = (base / Path(*PurePosixPath(rel).parts)).resolve()
        if not p.is_relative_to(base) or p == base:
            raise PathConfinementError(f"manifest escapes workdir: {rel!r}")
        return p

    @staticmethod
    def _create_args(cfg: dict) -> list[str]:
        return ["create", "deployment", cfg["name"], f"--image={cfg['image']}",
                f"--replicas={cfg['replicas']}", "-n", cfg["namespace"]]

    # -- API
    def doctor(self, host: HostRecord) -> list[str]:
        problems = []
        if host.os_family not in self.platforms:
            problems.append(f"unsupported platform: {host.os_family}")
        have = host.tools if host.tools is not None else ({"kubectl"} if self._runner.which("kubectl") else set())
        problems += [f"missing_tool: {t}" for t in sorted(self.required_tools - set(have))]
        return problems

    def deploy(self, req: DeployRequest) -> DeployResult:
        cfg = _validate(req.config, req.artifact, req.target_id)
        root = self._root(req.workdir, req.target_id)
        mpath = self._manifest_path(req.workdir, cfg["manifest"]) if cfg["manifest"] else None
        cdig = config_digest(req.artifact, cfg)
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created)
        endpoints = {"namespace": cfg["namespace"], "deployment": cfg["name"]}
        up_to_date = prior.get("config_digest") == cdig
        warnings: list[str] = []

        if mpath is not None:
            cmd = ["apply", "-f", str(mpath), "-n", cfg["namespace"]]
            if cfg["image"] and "image" in req.config:
                warnings.append("kubernetes: config.image is ignored when config.manifest is set")
        else:
            cmd = self._create_args(cfg)

        if req.dry_run:
            note = "dry-run: already up to date" if up_to_date else f"dry-run: would run: kubectl {' '.join(cmd)}"
            return DeployResult(handle, endpoints, (note, *warnings))
        if up_to_date:
            return DeployResult(handle, endpoints, tuple(warnings))
        if mpath is not None and not mpath.is_file():
            raise ConfigError(f"kubernetes: manifest not found: {cfg['manifest']}")

        if mpath is None and prior:  # create is not an update: replace the prior deployment
            self._kubectl(["delete", "deployment", prior.get("name", cfg["name"]),
                           "-n", prior.get("namespace", cfg["namespace"]), "--ignore-not-found"], 120,
                          _context(prior.get("context")))
        r = self._kubectl(cmd, 300, cfg.get("context"))
        if r.exit_code != 0:
            raise OrchestratorError(f"kubectl {cmd[0]} failed: {r.stderr.strip()}")

        root.mkdir(parents=True, exist_ok=True)
        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created, "config_digest": cdig, "artifact_digest": req.artifact.digest,
            **cfg,
        }, sort_keys=True))
        self._log(root, f"deployed {cfg['name']} in namespace {cfg['namespace']} via kubectl {cmd[0]}")
        return DeployResult(handle, endpoints, tuple(warnings))

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        st = self._load(root)
        try:
            ns, name, context = self._target(root)
            r = self._kubectl(["get", "deployment", name, "-n", ns, "-o", "json"], 60, context)
        except (DriverUnavailableError, MissingToolError) as e:
            return DeploymentStatus("unknown", False, str(e), st)
        if r.exit_code != 0:
            err = r.stderr.strip()
            # a manifest need not create a deployment with this name
            if "notfound" in err.replace(" ", "").lower() and not st.get("manifest"):
                return DeploymentStatus("failed", False, "deployment not found in cluster", st)
            return DeploymentStatus("unknown", False, f"cluster check failed: {err}", st)
        try:
            doc = json.loads(r.stdout)
            want = doc["spec"].get("replicas", 1)
            ready = doc.get("status", {}).get("readyReplicas", 0)
        except (ValueError, KeyError, TypeError, AttributeError):
            return DeploymentStatus("unknown", False, "unreadable kubectl output", st)
        msg = f"{ready}/{want} replicas ready"
        if want == 0:
            return DeploymentStatus("stopped", False, msg, st)
        if ready >= want:
            return DeploymentStatus("running", True, msg, st)
        return DeploymentStatus("degraded" if ready else "pending", False, msg, st)

    def _target(self, root: Path) -> tuple[str, str, str | None]:
        st = self._load(root)
        return _dns(st.get("namespace"), "namespace"), _dns(st.get("name"), "name"), _context(st.get("context"))

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
        if isinstance(tail, bool) or not isinstance(tail, int) or tail < 0:
            raise ConfigError("tail must be a non-negative int")
        if since is not None and not _SINCE_RE.match(since):
            raise ConfigError(f"invalid since value {since!r}")
        root = self._handle_root(handle)
        if root is None:
            return ""
        ns, name, context = self._target(root)
        args = ["logs", f"deployment/{name}", "-n", ns, f"--tail={tail}"]
        if since:
            args.append(f"--since={since}")
        try:
            r = self._kubectl(args, 60, context)
        except (DriverUnavailableError, MissingToolError):
            r = None
        if r is not None and r.exit_code == 0:
            return r.stdout + r.stderr
        ev = root / "events.log"
        if not ev.exists():
            return ""
        lines = ev.read_text().splitlines()
        picked = lines[-tail:] if tail > 0 else []
        return "\n".join(picked) + "\n" if picked else ""

    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult:
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ConfigError("exec argv must be a non-empty list of strings")
        root = self._handle_root(handle)
        if root is None:
            return ExecResult(1, "", "deployment not found")
        ns, name, context = self._target(root)
        r = self._kubectl(["exec", f"deployment/{name}", "-n", ns, "--", *argv], timeout_s, context)
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        st = self._load(root)
        try:
            ns, name, context = self._target(root)
            if st.get("manifest"):
                # state lives at <workdir>/kubernetes/<id>; manifest is relative to <workdir>
                mpath = self._manifest_path(root.parent.parent, st["manifest"])
                args = ["delete", "-f", str(mpath), "-n", ns, "--ignore-not-found"]
            else:
                args = ["delete", "deployment", name, "-n", ns, "--ignore-not-found"]
            r = self._kubectl(args, 120, context)
            if r.exit_code != 0 and "not found" not in (r.stderr + r.stdout).lower() and not force:
                raise OrchestratorError(f"kubectl delete failed: {r.stderr.strip()}")
        except (DriverUnavailableError, MissingToolError, ConfigError, PathConfinementError):
            if not force:
                raise  # cannot prove it is gone; force=True swallows
        shutil.rmtree(root, ignore_errors=force)


DRIVER = KubernetesDriver()


def _fake_kubectl(argv: list[str]) -> RunResult:
    if argv[0] != "kubectl":
        return RunResult(127, "", "not found")
    sub = [a for a in argv[1:] if not a.startswith("--context=")][:1]
    if sub == ["get"]:
        return RunResult(0, json.dumps({"spec": {"replicas": 1}, "status": {"readyReplicas": 1}}), "")
    if sub and sub[0] in {"apply", "create", "get", "logs", "exec", "delete"}:
        return RunResult(0, "ok", "")
    return RunResult(1, "", f"unsupported fake command {sub}")


def make_test_driver() -> KubernetesDriver:
    return KubernetesDriver(runner=FakeRunner(_fake_kubectl, tools={"kubectl"}))


def _build_examples() -> list[DeployRequest]:
    wd = Path(tempfile.mkdtemp(prefix="devenv-k8s-ex-"))
    atexit.register(shutil.rmtree, wd, ignore_errors=True)
    art = ArtifactRef("oci_image", "example/app", "1.0.0", "sha256:" + "c" * 64,
                      uri="oci://registry.invalid/example/app:1.0.0")
    cfg = {"namespace": "default", "name": "example-app", "replicas": 2}
    return [
        DeployRequest("ex-dry", "localhost", art, cfg, wd, dry_run=True),
        DeployRequest("ex-run", "localhost", art, cfg, wd),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
