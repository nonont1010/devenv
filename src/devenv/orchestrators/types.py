"""Orchestrator contract types (self-contained; see contracts/orchestrator.md).

Note: the spec lists both a ``status: str`` attribute and a ``status()`` method
on ``OrchestratorDriver``; they collide. The maturity attribute is therefore
named ``maturity`` here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol, runtime_checkable
from pathlib import Path

TARGET_KINDS = frozenset({"filesystem", "container", "vm", "kubernetes", "orchestrator_ext"})
PHASES = frozenset({"pending", "running", "degraded", "failed", "stopped", "unknown"})


# ---------------------------------------------------------------- errors
class OrchestratorError(Exception):
    """Base class for orchestrator failures."""

    code = "orchestrator_error"


class UnknownDriverError(OrchestratorError, KeyError):
    code = "unknown_driver"

    def __str__(self) -> str:  # KeyError would repr() the message
        return str(self.args[0]) if self.args else ""


class ConfigError(OrchestratorError, ValueError):
    code = "invalid_config"


class PathConfinementError(OrchestratorError, ValueError):
    code = "path_confinement"


class DigestMismatchError(OrchestratorError):
    code = "digest_mismatch"


class MissingToolError(OrchestratorError):
    code = "missing_tool"


class DriverUnavailableError(OrchestratorError):
    """Backend (e.g. docker daemon) not reachable."""

    code = "backend_unavailable"


# ---------------------------------------------------------------- data
@dataclass(frozen=True)
class ArtifactRef:
    kind: str
    name: str
    version: str
    digest: str  # "sha256:<64 hex>"
    uri: str | None = None
    platform: str | None = None


@dataclass(frozen=True)
class HostRecord:
    id: str
    os_family: str = "linux"
    tools: frozenset[str] | None = None  # None = probe PATH


@dataclass(frozen=True)
class DeployRequest:
    target_id: str
    host_id: str
    artifact: ArtifactRef
    config: Mapping[str, Any]
    workdir: Path
    dry_run: bool = False


@dataclass(frozen=True)
class DeploymentHandle:
    orchestrator: str
    target_id: str
    host_id: str
    id: str
    created_at: str


@dataclass(frozen=True)
class DeployResult:
    handle: DeploymentHandle
    endpoints: Mapping[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeploymentStatus:
    phase: str
    healthy: bool
    message: str
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str


@runtime_checkable
class OrchestratorDriver(Protocol):
    name: str
    maturity: str  # "stable" | "beta" | "scaffold"
    platforms: frozenset[str]
    required_tools: frozenset[str]
    target_kinds: frozenset[str]

    def doctor(self, host: HostRecord) -> list[str]: ...
    def deploy(self, req: DeployRequest) -> DeployResult: ...
    def status(self, handle: DeploymentHandle) -> DeploymentStatus: ...
    def logs(self, handle: DeploymentHandle, *, since: str | None = None, tail: int = 200) -> str: ...
    def exec(self, handle: DeploymentHandle, argv: list[str], *, timeout_s: int = 120) -> ExecResult: ...
    def destroy(self, handle: DeploymentHandle, *, force: bool = False) -> None: ...


# ---------------------------------------------------------------- helpers
def now_rfc3339() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config_digest(artifact: ArtifactRef, config: Mapping[str, Any]) -> str:
    """Stable digest of (artifact digest, config) used for idempotency."""
    blob = json.dumps(
        {"artifact": artifact.digest, "config": dict(config)},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def check_config_keys(config: Mapping[str, Any], allowed: frozenset[str], driver: str) -> None:
    unknown = sorted(set(config) - allowed)
    if unknown:
        raise ConfigError(f"{driver}: unknown config keys {unknown}; allowed: {sorted(allowed)}")
