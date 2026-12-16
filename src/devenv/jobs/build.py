"""Standalone ``build``: run a command, then record an ArtifactRef from an output path."""

from __future__ import annotations

import hashlib
import shlex
from pathlib import Path
from typing import Any, Callable, Mapping

from devenv.core.errors import DevenvError
from devenv.orchestrators.runner import RunResult, SubprocessRunner
from devenv.registry import publish as registry_publish
from devenv.registry.types import ArtifactRecord

RunFn = Callable[..., RunResult]


def _bad(msg: str, *, path: str | None = None) -> DevenvError:
    return DevenvError("invalid_input", msg, path=path)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def run_build(
    *,
    name: str,
    version: str,
    artifact: Path,
    command: str | None = None,
    kind: str = "file",
    platform: str | None = None,
    publish: bool = False,
    dry_run: bool = False,
    root: Path | None = None,
    workdir: Path | None = None,
    runner: Any | None = None,
    registry_root: Path | None = None,
    timeout_s: int = 3600,
) -> dict[str, Any]:
    """Run optional *command*, require *artifact* exists, return artifact metadata.

    When *publish* is true, also store via the local registry backend.
    """
    if not isinstance(name, str) or not name:
        raise _bad("missing or invalid argument: name", path="name")
    if not isinstance(version, str) or not version:
        raise _bad("missing or invalid argument: version", path="version")
    art = Path(artifact).expanduser()
    cwd = Path(workdir) if workdir is not None else (Path(root) if root is not None else Path.cwd())

    if dry_run:
        return {
            "dry_run": True,
            "name": name,
            "version": version,
            "artifact": str(art),
            "command": command,
            "publish": publish,
        }

    if command:
        try:
            argv = shlex.split(command)
        except ValueError as exc:
            raise _bad(f"bad command: {exc}", path="command") from exc
        if not argv:
            raise _bad("empty command", path="command")
        run: RunFn
        if runner is None:
            run = SubprocessRunner().run
        elif hasattr(runner, "run"):
            run = runner.run
        else:
            run = runner
        result = run(argv, cwd=cwd, timeout_s=timeout_s, env=None)
        if result.exit_code == 124:
            raise DevenvError("dependency_fault", f"build timed out after {timeout_s}s")
        if result.exit_code != 0:
            detail = (result.stderr or result.stdout or f"exit {result.exit_code}").strip()
            raise DevenvError("dependency_fault", f"build failed: {detail[:200]}")

    resolved = art if art.is_absolute() else (cwd / art).resolve()
    if not resolved.is_file():
        raise _bad(f"build artifact not found: {resolved}", path="artifact")

    digest = _sha256_file(resolved)
    record: ArtifactRecord
    if publish:
        record = registry_publish(
            src=resolved,
            name=name,
            version=version,
            kind=kind,
            platform=platform,
            root=registry_root,
            repo_root=root,
        )
    else:
        record = ArtifactRecord(
            kind=kind,
            name=name,
            version=version,
            digest=digest,
            uri=resolved.as_uri(),
            platform=platform,
        )
    return {"artifact": record.to_dict(), "published": publish}
