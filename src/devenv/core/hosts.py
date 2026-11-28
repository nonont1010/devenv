"""Host registry: concrete hosts (local inventory) bound to committed host_type templates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import Config
from .envelope import ok_envelope, utc_now_iso
from .errors import DevenvError
from .schema import validate_host


@dataclass(frozen=True)
class Host:
    id: str
    host_type: str
    os_family: str
    arch: str
    roles: tuple[str, ...]
    reach: dict
    capabilities: dict
    display_name: str | None = None
    os_name: str | None = None
    ram_gib: float | None = None
    cpu_threads: int | None = None
    capacity_pool: str | None = None
    labels: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d: dict[str, Any] = {
            "id": self.id,
            "host_type": self.host_type,
            "os_family": self.os_family,
            "arch": self.arch,
            "roles": list(self.roles),
            "reach": dict(self.reach),
            "capabilities": {k: list(v) for k, v in self.capabilities.items()},
        }
        for key in ("display_name", "os_name", "ram_gib", "cpu_threads", "capacity_pool"):
            val = getattr(self, key)
            if val is not None:
                d[key] = val
        if self.labels:
            d["labels"] = dict(self.labels)
        return d


class HostRegistry:
    def __init__(self, hosts: list[Host]) -> None:
        self._hosts = {h.id: h for h in hosts}

    def list(self) -> list[Host]:
        return list(self._hosts.values())

    def get(self, host_id: str) -> Host:
        try:
            return self._hosts[host_id]
        except KeyError:
            raise DevenvError("unknown_host", f"unknown host id: {host_id}") from None

    def by_type(self, host_type: str) -> list[Host]:
        return [h for h in self._hosts.values() if h.host_type == host_type]


def _build_one(entry: Any, idx: int, host_types: dict) -> Host:
    where = f"hosts[{idx}]"
    if not isinstance(entry, dict):
        raise DevenvError("invalid_input", f"{where}: must be a mapping", path=where)
    htype = entry.get("host_type")
    tmpl = host_types.get(htype)
    if tmpl is None:
        raise DevenvError(
            "invalid_input", f"{where}: host_type {htype!r} not defined in host_types",
            path=f"{where}.host_type",
        )
    labels = {str(k): str(v) for k, v in (entry.get("labels") or {}).items()}
    record: dict[str, Any] = {
        "id": entry.get("id"),
        "host_type": htype,
        "os_family": entry.get("os_family", tmpl.get("os_family")),
        "arch": entry.get("arch", tmpl.get("arch")),
        "roles": list(entry.get("roles", tmpl.get("roles", []))),
        "reach": entry.get("reach") or {},
        "capabilities": entry.get("capabilities", tmpl.get("capabilities", {})),
    }
    for key in ("display_name", "os_name", "ram_gib", "cpu_threads"):
        if entry.get(key) is not None:
            record[key] = entry[key]
    pool = entry.get("capacity_pool", tmpl.get("default_capacity_pool"))
    if pool is not None:
        record["capacity_pool"] = pool
    if labels:
        record["labels"] = labels
    try:
        validate_host(record)
    except DevenvError as exc:
        raise DevenvError(exc.code, f"{where}: {exc.message}", path=f"{where}.{exc.path or ''}".rstrip(".")) from exc
    return Host(
        id=record["id"],
        host_type=htype,
        os_family=record["os_family"],
        arch=record["arch"],
        roles=tuple(record["roles"]),
        reach=dict(record["reach"]),
        capabilities={k: list(v) for k, v in record["capabilities"].items()},
        display_name=record.get("display_name"),
        os_name=record.get("os_name"),
        ram_gib=record.get("ram_gib"),
        cpu_threads=record.get("cpu_threads"),
        capacity_pool=record.get("capacity_pool"),
        labels=labels,
    )


def build_hosts(config: Config) -> HostRegistry:
    host_types = config.spec.get("host_types") or {}
    entries = config.spec.get("hosts") or []
    hosts: list[Host] = []
    seen: set[str] = set()
    for i, entry in enumerate(entries):
        h = _build_one(entry, i, host_types)
        if h.id in seen:
            raise DevenvError("invalid_input", f"duplicate host id: {h.id}", path=f"hosts[{i}].id")
        seen.add(h.id)
        hosts.append(h)
    return HostRegistry(hosts)


def hosts_list_envelope(config: Config) -> dict:
    started = utc_now_iso()
    reg = build_hosts(config)
    return ok_envelope(
        "hosts list",
        {"hosts": [h.to_dict() for h in reg.list()]},
        started_at=started,
        warnings=config.warnings,
    )
