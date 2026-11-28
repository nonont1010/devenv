"""Target registry from committed config (preferred_host_types, never hostnames)."""

from __future__ import annotations

from typing import Any

from .config import Config
from .envelope import ok_envelope, utc_now_iso
from .errors import DevenvError
from .hosts import Host, HostRegistry
from .schema import validate_target

SEED_TARGET_IDS = frozenset(
    {
        "local.fs",
        "linux.amd64.docker",
        "linux.arm64.docker",
        "linux.amd64.vm.ubuntu",
        "linux.amd64.vm.omarchy",
        "windows.amd64.vm",
        "windows.arm64.vm",
        "darwin.arm64.native",
        "darwin.arm64.tart",
        "freebsd.arm64.vm",
        "freebsd.amd64.vm",
        "openbsd.arm64.vm",
        "openbsd.amd64.vm",
        "k8s.default",
    }
)


class TargetRegistry:
    def __init__(self, targets: list[dict]) -> None:
        self._targets = {t["id"]: t for t in targets}

    def list(self) -> list[Any]:
        return [_View(t) for t in self._targets.values()]

    def get(self, target_id: str) -> Any:
        try:
            return _View(self._targets[target_id])
        except KeyError:
            raise DevenvError("unknown_target", f"unknown target id: {target_id}") from None

    def hosts_for(self, target_id: str, hosts: HostRegistry) -> list[Host]:
        """Hosts whose host_type is in the target's preferred_host_types (preference order)."""
        t = self.get(target_id)
        out: list[Host] = []
        for htype in t.preferred_host_types:
            out.extend(hosts.by_type(htype))
        return out


class _View:
    """Read-only attribute access over a validated target record."""

    def __init__(self, record: dict) -> None:
        self._r = record

    def __getattr__(self, name: str) -> Any:
        try:
            return self._r[name]
        except KeyError:
            if name in {"distro", "guest_driver", "default_task_profile", "labels", "preferred_hosts"}:
                return None
            raise AttributeError(name) from None

    def to_dict(self) -> dict:
        return dict(self._r)


def build_targets(config: Config) -> TargetRegistry:
    spec = config.spec
    host_types = set(spec.get("host_types") or {})
    profiles = set(spec.get("task_profiles") or {})
    records: list[dict] = []
    seen: set[str] = set()
    for i, t in enumerate(spec.get("targets") or []):
        where = f"targets[{i}]"
        try:
            validate_target(t)
        except DevenvError as exc:
            raise DevenvError(exc.code, f"{where}: {exc.message}", path=f"{where}.{exc.path or ''}".rstrip(".")) from exc
        for ht in t["preferred_host_types"]:
            if ht not in host_types:
                raise DevenvError(
                    "invalid_input", f"{where}: host_type {ht!r} not defined in host_types",
                    path=f"{where}.preferred_host_types",
                )
        prof = t.get("default_task_profile")
        if prof is not None and prof not in profiles:
            raise DevenvError(
                "invalid_input", f"{where}: default_task_profile {prof!r} not in task_profiles",
                path=f"{where}.default_task_profile",
            )
        if t["id"] in seen:
            raise DevenvError("invalid_input", f"duplicate target id: {t['id']}", path=f"{where}.id")
        seen.add(t["id"])
        records.append(t)
    return TargetRegistry(records)


def targets_list_envelope(config: Config) -> dict:
    started = utc_now_iso()
    reg = build_targets(config)
    return ok_envelope(
        "targets list",
        {"targets": [t.to_dict() for t in reg.list()]},
        started_at=started,
        warnings=config.warnings,
    )
