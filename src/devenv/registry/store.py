"""Local filesystem artifact registry (v1: regular files only).

Layout under ``<root>/``::

    blobs/sha256/<64hex>             raw file bytes
    refs/<safe_name>/<version>.json  ArtifactRef JSON

Directory / multi-file kinds are deferred: only regular files are stored.
Nexus/remote backends are out of scope for v1 (FS-first; ADR later).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from collections.abc import Mapping

from devenv.core.errors import DevenvError

from .types import ArtifactRecord

_ARTIFACT_KINDS = frozenset(
    {"file", "directory", "oci_image", "sbom", "checksums", "helm_chart", "vm_image"}
)
_SAFE_SEG = re.compile(r"^[A-Za-z0-9._-]+$")
_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
_HEX64 = re.compile(r"^[a-f0-9]{64}$")


def default_root(repo_root: Path) -> Path:
    """Return repo_root / 'target' / 'devenv' / 'registry'."""
    return Path(repo_root) / "target" / "devenv" / "registry"


def _bad(msg: str, *, path: str | None = None) -> DevenvError:
    return DevenvError("invalid_input", msg, path=path)


def _check_token(*, require_token: bool, token_env: str, environ: Mapping[str, str] | None = None) -> None:
    if not require_token:
        return
    val = (os.environ if environ is None else environ).get(token_env)
    if val is None or val == "":
        raise DevenvError("authz", f"missing secret env {token_env}")


def _resolve_root(*, root: Path | None, repo_root: Path | None) -> Path:
    if root is not None:
        return Path(root).expanduser().resolve()
    if repo_root is not None:
        return default_root(Path(repo_root)).expanduser().resolve()
    raise _bad("registry root required: pass root= or repo_root=")


def _safe_name(name: str) -> str:
    if not isinstance(name, str) or not name:
        raise _bad("artifact name must be a non-empty string", path="name")
    if name.startswith("/") or "\\" in name or "\0" in name:
        raise _bad(f"invalid artifact name: {name!r}", path="name")
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise _bad(f"invalid artifact name: {name!r}", path="name")
    if not all(_SAFE_SEG.match(p) for p in parts):
        raise _bad(f"invalid artifact name: {name!r}", path="name")
    return name


def _safe_version(version: str) -> str:
    if not isinstance(version, str) or not version:
        raise _bad("artifact version must be a non-empty string", path="version")
    if version in (".", "..") or "/" in version or "\\" in version or "\0" in version:
        raise _bad(f"invalid artifact version: {version!r}", path="version")
    if not _SAFE_SEG.match(version):
        raise _bad(f"invalid artifact version: {version!r}", path="version")
    return version


def _confine(root: Path, *parts: str) -> Path:
    """Join parts under root; ensure resolved path stays inside root."""
    candidate = (root.joinpath(*parts)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise _bad(f"path escapes registry root: {candidate}") from exc
    return candidate


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=".tmp-", suffix=".part")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out, src.open("rb") as inp:
            shutil.copyfileobj(inp, out, length=1 << 20)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _blob_path(root: Path, hex_digest: str) -> Path:
    if not _HEX64.match(hex_digest):
        raise _bad(f"invalid digest hex: {hex_digest!r}", path="digest")
    return _confine(root, "blobs", "sha256", hex_digest)


def _ref_path(root: Path, name: str, version: str) -> Path:
    safe = _safe_name(name)
    ver = _safe_version(version)
    parts = ("refs", *safe.split("/"), f"{ver}.json")
    return _confine(root, *parts)


def _record_from_ref(data: dict, *, blob: Path) -> ArtifactRecord:
    kind = data.get("kind")
    name = data.get("name")
    version = data.get("version")
    digest = data.get("digest")
    if not all(isinstance(x, str) and x for x in (kind, name, version, digest)):
        raise _bad("corrupt ref metadata: missing required fields")
    if not _DIGEST_RE.match(digest):  # type: ignore[arg-type]
        raise _bad(f"corrupt ref digest: {digest!r}")
    return ArtifactRecord(
        kind=kind,  # type: ignore[arg-type]
        name=name,  # type: ignore[arg-type]
        version=version,  # type: ignore[arg-type]
        digest=digest,  # type: ignore[arg-type]
        uri=blob.as_uri(),
        platform=data.get("platform") if isinstance(data.get("platform"), str) else None,
    )


def _latest_version(refs_dir: Path) -> str:
    if not refs_dir.is_dir():
        raise _bad(f"no versions published for name under {refs_dir.name!r}", path="name")
    versions = sorted(
        p.stem for p in refs_dir.iterdir() if p.is_file() and p.suffix == ".json" and _SAFE_SEG.match(p.stem)
    )
    if not versions:
        raise _bad(f"no versions published under {refs_dir}", path="version")
    return versions[-1]


def publish(
    *,
    src: Path,
    name: str,
    version: str,
    kind: str = "file",
    platform: str | None = None,
    root: Path | None = None,
    repo_root: Path | None = None,
    require_token: bool = False,
    token_env: str = "DEVENV_REGISTRY_TOKEN",
    environ: Mapping[str, str] | None = None,
) -> ArtifactRecord:
    """Copy src into content-addressed blob store; write ref metadata; return ArtifactRecord."""
    _check_token(require_token=require_token, token_env=token_env, environ=environ)
    if kind not in _ARTIFACT_KINDS:
        raise _bad(
            f"invalid artifact kind {kind!r}; expected one of {sorted(_ARTIFACT_KINDS)}",
            path="kind",
        )
    src_path = Path(src).expanduser().resolve()
    # v1: content-address file bytes only (directory trees deferred).
    if not src_path.is_file():
        raise _bad(
            f"v1 registry supports regular files only; got {src_path}",
            path="src",
        )

    reg_root = _resolve_root(root=root, repo_root=repo_root)
    reg_root.mkdir(parents=True, exist_ok=True)

    hex_digest = _sha256_file(src_path)
    digest = f"sha256:{hex_digest}"
    blob = _blob_path(reg_root, hex_digest)
    ref = _ref_path(reg_root, name, version)

    if ref.exists():
        existing = json.loads(ref.read_text(encoding="utf-8"))
        existing_digest = existing.get("digest")
        if existing_digest != digest:
            raise _bad(
                f"ref {name!r}@{version!r} already exists with different digest "
                f"{existing_digest!r} != {digest!r}",
                path="version",
            )

    if not blob.exists():
        _atomic_copy(src_path, blob)

    record = ArtifactRecord(
        kind=kind,
        name=_safe_name(name),
        version=_safe_version(version),
        digest=digest,
        uri=blob.as_uri(),
        platform=platform,
    )
    _atomic_write_json(ref, record.to_dict())
    return record


def pull(
    *,
    name: str,
    dest: Path,
    version: str | None = None,
    digest: str | None = None,
    root: Path | None = None,
    repo_root: Path | None = None,
    require_token: bool = False,
    token_env: str = "DEVENV_REGISTRY_TOKEN",
    environ: Mapping[str, str] | None = None,
) -> ArtifactRecord:
    """Resolve ref, copy blob to dest, return ArtifactRecord."""
    _check_token(require_token=require_token, token_env=token_env, environ=environ)
    if digest is not None and not _DIGEST_RE.match(digest):
        raise _bad(f"digest must match ^sha256:[a-f0-9]{{64}}$, got {digest!r}", path="digest")

    reg_root = _resolve_root(root=root, repo_root=repo_root)
    safe = _safe_name(name)
    refs_dir = _confine(reg_root, "refs", *safe.split("/"))

    if version is None:
        version = _latest_version(refs_dir)
    else:
        _safe_version(version)

    ref = _ref_path(reg_root, name, version)
    if not ref.is_file():
        raise _bad(f"artifact ref not found: {name!r}@{version!r}", path="name")

    data = json.loads(ref.read_text(encoding="utf-8"))
    stored_digest = data.get("digest")
    if not isinstance(stored_digest, str) or not _DIGEST_RE.match(stored_digest):
        raise _bad(f"corrupt ref digest for {name!r}@{version!r}")
    if digest is not None and digest != stored_digest:
        raise _bad(f"digest mismatch: expected {digest}, stored {stored_digest}", path="digest")

    hex_part = stored_digest.split(":", 1)[1]
    blob = _blob_path(reg_root, hex_part)
    if not blob.is_file():
        raise _bad(f"blob missing for digest {stored_digest}", path="digest")

    dest_path = Path(dest).expanduser().resolve()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_copy(blob, dest_path)

    return _record_from_ref(data, blob=blob)
