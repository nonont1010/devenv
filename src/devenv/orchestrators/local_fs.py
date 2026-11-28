"""local_fs driver: copy an artifact into a jailed workdir.

Layout under ``<workdir>/local_fs/<target_id>/``::

    state.json   marker + digests (required for destroy)
    events.log   append-only log returned by ``logs``
    payload/     the deployed artifact
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import atexit
from dataclasses import replace
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

from .runner import Runner, SubprocessRunner
from .types import (
    ArtifactRef, ConfigError, DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus,
    DigestMismatchError, ExecResult, HostRecord, PathConfinementError, check_config_keys,
    config_digest, now_rfc3339,
)

_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ALLOWED_CONFIG = frozenset({"dest"})
_KINDS = frozenset({"file", "directory"})
_SUBDIR = "local_fs"
_MARKER = "state.json"


def sha256_path(p: Path) -> str:
    """sha256 of a file, or a stable tree hash for a directory. Symlinks are rejected."""
    if p.is_symlink():
        raise PathConfinementError(f"symlink not allowed in artifact: {p}")
    h = hashlib.sha256()
    if p.is_file():
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    if p.is_dir():
        for root, dirs, files in os.walk(p):
            dirs.sort()
            for name in sorted(dirs + files):
                if (Path(root) / name).is_symlink():
                    raise PathConfinementError(f"symlink not allowed in artifact: {Path(root) / name}")
            for name in sorted(files):
                fp = Path(root) / name
                h.update(fp.relative_to(p).as_posix().encode() + b"\0")
                h.update(sha256_path(fp).encode() + b"\n")
        return h.hexdigest()
    raise ConfigError(f"artifact source does not exist: {p}")


def _validate_dest(dest: object) -> PurePosixPath:
    if not isinstance(dest, str) or not dest:
        raise ConfigError("local_fs: config.dest must be a non-empty string")
    if "\0" in dest or "\\" in dest:
        raise PathConfinementError(f"illegal characters in dest: {dest!r}")
    pp = PurePosixPath(dest)
    if pp.is_absolute():
        raise PathConfinementError(f"dest must be relative: {dest!r}")
    if any(part in ("..", ".", "") for part in dest.split("/")):
        raise PathConfinementError(f"dest must not contain '.', '..' or empty parts: {dest!r}")
    return pp


def _confine(base: Path, rel: PurePosixPath) -> Path:
    """Return base/rel; ensure the fully-resolved path stays inside base."""
    # ``base`` is lexically trusted (workdir already resolved); symlinks below it
    # are followed by resolve() and must not lead outside it.
    target = (base / Path(*rel.parts)).resolve()
    if not target.is_relative_to(base) or target == base:
        raise PathConfinementError(f"path escapes jail: {rel}")
    return target


def _source_of(artifact: ArtifactRef) -> Path:
    if artifact.kind not in _KINDS:
        raise ConfigError(f"local_fs: unsupported artifact kind {artifact.kind!r}; use {sorted(_KINDS)}")
    if not artifact.uri:
        raise ConfigError("local_fs: artifact.uri (file://...) is required")
    u = urlparse(artifact.uri)
    if u.scheme == "file":
        raw = unquote(u.path)
    elif u.scheme == "":
        raw = artifact.uri
    else:
        raise ConfigError(f"local_fs: unsupported uri scheme {u.scheme!r}")
    p = Path(raw)
    if not p.is_absolute():
        raise ConfigError("local_fs: artifact uri must be an absolute path")
    if not p.exists():
        raise ConfigError(f"local_fs: artifact source not found: {p}")
    return p


class LocalFsDriver:
    name = "local_fs"
    maturity = "stable"
    platforms = frozenset({"linux", "darwin", "windows", "freebsd", "openbsd"})
    required_tools: frozenset[str] = frozenset()
    target_kinds = frozenset({"filesystem"})

    def __init__(self, runner: Runner | None = None) -> None:
        self._runner = runner or SubprocessRunner()

    # -- helpers
    def _root(self, workdir: Path, target_id: str) -> Path:
        if not isinstance(target_id, str) or not _TARGET_RE.match(target_id) or target_id.endswith("."):
            raise PathConfinementError(f"invalid target_id: {target_id!r}")
        return workdir.resolve() / _SUBDIR / target_id

    def _handle_root(self, handle: DeploymentHandle) -> Path | None:
        """Validate a handle's id; return its root if it exists, None if gone."""
        root = Path(handle.id)
        if not root.is_absolute() or ".." in root.parts:
            raise PathConfinementError(f"invalid handle id: {handle.id!r}")
        if root.name != handle.target_id or root.parent.name != _SUBDIR:
            raise PathConfinementError(f"handle id does not look like a local_fs deployment: {handle.id!r}")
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
        return []

    def deploy(self, req: DeployRequest) -> DeployResult:
        check_config_keys(req.config, _ALLOWED_CONFIG, self.name)
        src = _source_of(req.artifact)
        dest = _validate_dest(req.config.get("dest", src.name))
        root = self._root(req.workdir, req.target_id)
        payload_dir = root / "payload"
        # Confinement check (resolves any pre-existing symlinks) before any write.
        target = _confine(payload_dir, dest)

        actual = "sha256:" + sha256_path(src)
        if actual != req.artifact.digest:
            raise DigestMismatchError(f"artifact digest mismatch: declared {req.artifact.digest}, actual {actual}")

        cdig = config_digest(req.artifact, {**req.config, "dest": dest.as_posix()})
        prior = self._load(root) if (root / _MARKER).is_file() else {}
        created_at = prior.get("created_at") or now_rfc3339()
        handle = DeploymentHandle(self.name, req.target_id, req.host_id, str(root), created_at)
        endpoints = {"path": str(target)}

        up_to_date = (
            prior.get("config_digest") == cdig
            and target.exists()
            and "sha256:" + sha256_path(target) == req.artifact.digest
        )
        if req.dry_run:
            note = "dry-run: already up to date" if up_to_date else f"dry-run: would copy {src} -> {target}"
            return DeployResult(handle, endpoints, (note,))
        if up_to_date:
            return DeployResult(handle, endpoints, ())

        root.mkdir(parents=True, exist_ok=True)
        payload_dir.mkdir(exist_ok=True)
        # Re-confine now that dirs exist (catches symlinked payload dir / parents).
        target = _confine(payload_dir, dest)
        target.parent.mkdir(parents=True, exist_ok=True)

        tmp = Path(tempfile.mkdtemp(prefix=".stage-", dir=root))
        try:
            staged = tmp / "item"
            if src.is_dir():
                shutil.copytree(src, staged, symlinks=True)
            else:
                shutil.copy2(src, staged)
            if "sha256:" + sha256_path(staged) != req.artifact.digest:
                raise DigestMismatchError("artifact changed while copying")
            if target.exists() or target.is_symlink():
                old = tmp / "old"
                os.replace(target, old)
            os.replace(staged, target)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        (root / _MARKER).write_text(json.dumps({
            "driver": self.name, "target_id": req.target_id, "host_id": req.host_id,
            "created_at": created_at, "config_digest": cdig,
            "artifact_digest": req.artifact.digest, "dest": dest.as_posix(),
        }, sort_keys=True))
        self._log(root, f"deployed {req.artifact.name}@{req.artifact.digest} -> {dest.as_posix()}")
        return DeployResult(handle, endpoints, ())

    def status(self, handle: DeploymentHandle) -> DeploymentStatus:
        root = self._handle_root(handle)
        if root is None:
            return DeploymentStatus("stopped", False, "not deployed", {})
        st = self._load(root)
        target = root / "payload" / st.get("dest", "")
        if not st.get("dest") or not target.exists():
            return DeploymentStatus("failed", False, "payload missing", st)
        actual = "sha256:" + sha256_path(target)
        if actual != st.get("artifact_digest"):
            return DeploymentStatus("degraded", False, "payload drifted from recorded digest", {**st, "actual": actual})
        return DeploymentStatus("running", True, "payload present", st)

    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str:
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
        r = self._runner.run(argv, timeout_s=timeout_s, cwd=root / "payload")
        return ExecResult(r.exit_code, r.stdout, r.stderr)

    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None:
        root = self._handle_root(handle)
        if root is None:
            return
        shutil.rmtree(root, ignore_errors=force)


DRIVER = LocalFsDriver()


def make_test_driver() -> LocalFsDriver:
    from .runner import FakeRunner
    return LocalFsDriver(runner=FakeRunner(tools=set()))


# ---------------------------------------------------------------- EXAMPLES
def _build_examples() -> list[DeployRequest]:
    base = Path(tempfile.mkdtemp(prefix="devenv-localfs-ex-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    f = base / "hello.txt"
    f.write_text("hello devenv\n")
    d = base / "bundle"
    (d / "sub").mkdir(parents=True)
    (d / "a.txt").write_text("a")
    (d / "sub" / "b.txt").write_text("b")
    wd = base / "work"
    out = []
    for tid, kind, p in (("ex-file", "file", f), ("ex-dir", "directory", d)):
        art = ArtifactRef(kind, p.name, "1.0.0", "sha256:" + sha256_path(p), uri=p.as_uri())
        out.append(DeployRequest(tid, "localhost", art, {}, wd))
    return out


EXAMPLES: list[DeployRequest] = _build_examples()
