"""Registry facade: select local FS or remote OCI backend (ADR 0002)."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Mapping

from devenv.core.errors import DevenvError

from . import store
from .types import ArtifactRecord

__all__ = ["default_root", "publish", "pull"]

_BACKENDS = frozenset({"local", "oci"})


def default_root(repo_root: Path) -> Path:
    return store.default_root(repo_root)


def _backend(name: str | None) -> str:
    b = (name or "local").strip().lower()
    if b not in _BACKENDS:
        raise DevenvError(
            "invalid_input",
            f"unknown registry backend {name!r}; expected one of {sorted(_BACKENDS)}",
            path="backend",
        )
    return b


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
    backend: str = "local",
    base_url: str | None = None,
    http_client: object | None = None,
) -> ArtifactRecord:
    """Publish via the selected backend. Remote OCI requires token + base_url."""
    b = _backend(backend)
    if b == "local":
        return store.publish(
            src=src,
            name=name,
            version=version,
            kind=kind,
            platform=platform,
            root=root,
            repo_root=repo_root,
            require_token=require_token,
            token_env=token_env,
            environ=environ,
        )
    from . import oci as oci_backend

    return oci_backend.publish(
        src=src,
        name=name,
        version=version,
        kind=kind,
        platform=platform,
        base_url=base_url,
        require_token=True,  # remote always requires token
        token_env=token_env,
        environ=environ,
        http_client=http_client,
    )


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
    backend: str = "local",
    base_url: str | None = None,
    http_client: object | None = None,
) -> ArtifactRecord:
    b = _backend(backend)
    if b == "local":
        return store.pull(
            name=name,
            dest=dest,
            version=version,
            digest=digest,
            root=root,
            repo_root=repo_root,
            require_token=require_token,
            token_env=token_env,
            environ=environ,
        )
    from . import oci as oci_backend

    return oci_backend.pull(
        name=name,
        dest=dest,
        version=version,
        digest=digest,
        base_url=base_url,
        require_token=True,
        token_env=token_env,
        environ=environ,
        http_client=http_client,
    )
