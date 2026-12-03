"""Trust types: ArtifactRef signature + mgtls doctor report."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SignatureRecord:
    """Detached signature matching artifact.schema.json ``signatures[]`` (+ digest)."""

    scheme: str  # mgtls | ad_hoc | cosign | gpg
    value: str
    digest: str  # sha256:<64 hex>

    def to_dict(self) -> dict[str, Any]:
        return {"scheme": self.scheme, "value": self.value, "digest": self.digest}


@dataclass(frozen=True)
class TrustDoctorReport:
    """Readiness of the mgtls trust backend (env-injected)."""

    mgtls_found: bool
    mgtls_path: str | None
    signing_identity_set: bool
    ok: bool
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "mgtls_found": self.mgtls_found,
            "mgtls_path": self.mgtls_path,
            "signing_identity_set": self.signing_identity_set,
            "warnings": list(self.warnings),
        }
