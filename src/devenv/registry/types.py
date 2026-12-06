"""Artifact registry record types (ArtifactRef-shaped)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ArtifactRecord:
    """Content-addressed artifact metadata matching artifact.schema.json."""

    kind: str
    name: str
    version: str
    digest: str  # sha256:<64 hex>
    uri: str | None = None
    platform: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "kind": self.kind,
            "name": self.name,
            "version": self.version,
            "digest": self.digest,
        }
        if self.uri is not None:
            d["uri"] = self.uri
        if self.platform is not None:
            d["platform"] = self.platform
        return d
