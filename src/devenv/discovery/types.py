"""Lab discovery catalog types (ADR 0003)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CatalogEntry:
    """One discoverable lab capability or surface."""

    id: str
    kind: str
    title: str
    summary: str
    status: str
    how_to_connect: dict[str, Any]
    tools: list[str]
    tags: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "summary": self.summary,
            "status": self.status,
            "how_to_connect": dict(self.how_to_connect),
            "tools": list(self.tools),
            "tags": list(self.tags),
        }


@dataclass(frozen=True)
class CatalogSnapshot:
    """Point-in-time lab catalog payload (``devenv.lab_catalog/v1``)."""

    api_version: str
    generated_at: str
    entries: list[CatalogEntry]
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "api_version": self.api_version,
            "generated_at": self.generated_at,
            "entries": [e.to_dict() for e in self.entries],
            "notes": list(self.notes),
        }
