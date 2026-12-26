"""Remote OCI Distribution registry backend (ADR 0002 follow-up).

Pushes a single-layer OCI artifact (file bytes as one layer + tiny config).
Requires ``DEVENV_REGISTRY_TOKEN`` (Bearer) and a registry ``base_url``
(e.g. ``https://registry.example/v2`` *without* trailing slash after host —
pass ``https://host`` or ``https://host/v2``; ``/v2`` is normalized).

Uses ``httpx`` (http extra). Injectable ``http_client`` for tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from devenv.core.errors import DevenvError

from .types import ArtifactRecord

_ARTIFACT_KINDS = frozenset(
    {"file", "directory", "oci_image", "sbom", "checksums", "helm_chart", "vm_image"}
)
_SAFE_SEG = re.compile(r"^[A-Za-z0-9._-]+$")
_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
_LAYER_MT = "application/vnd.devenv.file.v1"
_CONFIG_MT = "application/vnd.oci.image.config.v1+json"
_MANIFEST_MT = "application/vnd.oci.image.manifest.v1+json"


def _bad(msg: str, *, path: str | None = None) -> DevenvError:
    return DevenvError("invalid_input", msg, path=path)


def _check_token(*, require_token: bool, token_env: str, environ: Mapping[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    if not require_token:
        return env.get(token_env, "") or ""
    val = env.get(token_env)
    if val is None or val == "":
        raise DevenvError("authz", f"missing secret env {token_env}")
    return val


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
    return name.lower()


def _safe_version(version: str) -> str:
    if not isinstance(version, str) or not version:
        raise _bad("artifact version must be a non-empty string", path="version")
    if version in (".", "..") or "/" in version or "\\" in version or "\0" in version:
        raise _bad(f"invalid artifact version: {version!r}", path="version")
    if not _SAFE_SEG.match(version):
        raise _bad(f"invalid artifact version: {version!r}", path="version")
    return version


def _normalize_base(base_url: str | None) -> str:
    if not isinstance(base_url, str) or not base_url.strip():
        raise _bad(
            "oci backend requires base_url (registry root, e.g. https://LAB_HOST:5000)",
            path="base_url",
        )
    base = base_url.strip().rstrip("/")
    if base.endswith("/v2"):
        return base
    return f"{base}/v2"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _client(http_client: Any | None, token: str) -> Any:
    if http_client is not None:
        return http_client
    try:
        import httpx
    except ImportError as exc:
        raise DevenvError(
            "missing_tool",
            "oci registry backend requires httpx (uv sync --extra http)",
        ) from exc
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.Client(headers=headers, timeout=60.0)


def _upload_blob(client: Any, base: str, name: str, data: bytes) -> str:
    digest = f"sha256:{_sha256_bytes(data)}"
    start = client.post(f"{base}/{name}/blobs/uploads/")
    if start.status_code not in (202, 201):
        raise DevenvError(
            "dependency_fault",
            f"oci upload start failed: HTTP {start.status_code}",
        )
    location = start.headers.get("Location") or start.headers.get("location")
    if not location:
        raise DevenvError("dependency_fault", "oci upload start missing Location header")
    # Absolute or relative Location
    if location.startswith("http://") or location.startswith("https://"):
        upload_url = location
    else:
        # Relative to host of base
        root = base.rsplit("/v2", 1)[0]
        upload_url = urljoin(root + "/", location.lstrip("/"))
    sep = "&" if "?" in upload_url else "?"
    put = client.put(
        f"{upload_url}{sep}digest={digest}",
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )
    if put.status_code not in (201, 202, 200):
        raise DevenvError(
            "dependency_fault",
            f"oci blob upload failed: HTTP {put.status_code}",
        )
    return digest


def publish(
    *,
    src: Path,
    name: str,
    version: str,
    kind: str = "file",
    platform: str | None = None,
    base_url: str | None = None,
    require_token: bool = True,
    token_env: str = "DEVENV_REGISTRY_TOKEN",
    environ: Mapping[str, str] | None = None,
    http_client: Any | None = None,
) -> ArtifactRecord:
    token = _check_token(require_token=require_token, token_env=token_env, environ=environ)
    if kind not in _ARTIFACT_KINDS:
        raise _bad(
            f"invalid artifact kind {kind!r}; expected one of {sorted(_ARTIFACT_KINDS)}",
            path="kind",
        )
    src_path = Path(src).expanduser().resolve()
    if not src_path.is_file():
        raise _bad(f"oci backend supports regular files only; got {src_path}", path="src")

    display_name = name
    oci_name = _safe_name(name)
    tag = _safe_version(version)
    base = _normalize_base(base_url)
    data = src_path.read_bytes()
    layer_digest = f"sha256:{_sha256_file(src_path)}"

    client = _client(http_client, token)
    owns = http_client is None
    try:
        layer_d = _upload_blob(client, base, oci_name, data)
        if layer_d != layer_digest:
            raise DevenvError("internal", "oci layer digest mismatch after upload")
        config = b"{}"
        config_d = _upload_blob(client, base, oci_name, config)
        manifest = {
            "schemaVersion": 2,
            "mediaType": _MANIFEST_MT,
            "config": {
                "mediaType": _CONFIG_MT,
                "digest": config_d,
                "size": len(config),
            },
            "layers": [
                {
                    "mediaType": _LAYER_MT,
                    "digest": layer_d,
                    "size": len(data),
                    "annotations": {
                        "org.opencontainers.image.title": display_name,
                        "devenv.artifact.kind": kind,
                    },
                }
            ],
        }
        if platform:
            manifest["annotations"] = {"devenv.artifact.platform": platform}
        body = json.dumps(manifest, separators=(",", ":")).encode()
        put = client.put(
            f"{base}/{oci_name}/manifests/{tag}",
            content=body,
            headers={"Content-Type": _MANIFEST_MT},
        )
        if put.status_code not in (201, 200):
            raise DevenvError(
                "dependency_fault",
                f"oci manifest put failed: HTTP {put.status_code}",
            )
    finally:
        if owns and hasattr(client, "close"):
            client.close()

    uri = f"{base}/{oci_name}/manifests/{tag}"
    return ArtifactRecord(
        kind=kind,
        name=display_name,
        version=tag,
        digest=layer_digest,
        uri=uri,
        platform=platform,
    )


def pull(
    *,
    name: str,
    dest: Path,
    version: str | None = None,
    digest: str | None = None,
    base_url: str | None = None,
    require_token: bool = True,
    token_env: str = "DEVENV_REGISTRY_TOKEN",
    environ: Mapping[str, str] | None = None,
    http_client: Any | None = None,
) -> ArtifactRecord:
    token = _check_token(require_token=require_token, token_env=token_env, environ=environ)
    if digest is not None and not _DIGEST_RE.match(digest):
        raise _bad(f"digest must match ^sha256:[a-f0-9]{{64}}$, got {digest!r}", path="digest")
    if version is None:
        raise _bad("oci pull requires version (tag)", path="version")
    oci_name = _safe_name(name)
    tag = _safe_version(version)
    base = _normalize_base(base_url)

    client = _client(http_client, token)
    owns = http_client is None
    try:
        man = client.get(
            f"{base}/{oci_name}/manifests/{tag}",
            headers={"Accept": _MANIFEST_MT},
        )
        if man.status_code == 404:
            raise _bad(f"artifact ref not found: {name!r}@{tag}", path="name")
        if man.status_code != 200:
            raise DevenvError(
                "dependency_fault",
                f"oci manifest get failed: HTTP {man.status_code}",
            )
        manifest = man.json()
        layers = manifest.get("layers") or []
        if not layers:
            raise DevenvError("dependency_fault", "oci manifest has no layers")
        layer = layers[0]
        layer_digest = layer.get("digest")
        if not isinstance(layer_digest, str) or not _DIGEST_RE.match(layer_digest):
            raise DevenvError("dependency_fault", "oci layer digest missing or invalid")
        if digest is not None and digest != layer_digest:
            raise _bad(
                f"digest mismatch: expected {digest}, stored {layer_digest}",
                path="digest",
            )
        blob = client.get(f"{base}/{oci_name}/blobs/{layer_digest}")
        if blob.status_code != 200:
            raise DevenvError(
                "dependency_fault",
                f"oci blob get failed: HTTP {blob.status_code}",
            )
        data = blob.content
        got = f"sha256:{_sha256_bytes(data)}"
        if got != layer_digest:
            raise DevenvError("dependency_fault", "oci blob digest mismatch after download")
    finally:
        if owns and hasattr(client, "close"):
            client.close()

    dest_path = Path(dest).expanduser().resolve()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(data)

    kind = "file"
    ann = (layer.get("annotations") or {}) if isinstance(layer, dict) else {}
    if isinstance(ann.get("devenv.artifact.kind"), str):
        kind = ann["devenv.artifact.kind"]

    return ArtifactRecord(
        kind=kind,
        name=name,
        version=tag,
        digest=layer_digest,
        uri=f"{base}/{oci_name}/blobs/{layer_digest}",
        platform=None,
    )
