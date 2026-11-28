"""Capacity catalog + smallest-fit scheduler (contracts/capacity.md)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .config import Config
from .errors import DevenvError
from .hosts import Host
from .schema import validate_capacity

PROVIDERS = ("aws", "azure", "gcp")


def capacity_catalog(config: Config) -> dict[str, dict]:
    cat = config.spec.get("capacity") or {}
    for cid, prof in cat.items():
        try:
            validate_capacity({"id": cid, **prof})
        except DevenvError as exc:
            raise DevenvError(exc.code, f"capacity.{cid}: {exc.message}", path=f"capacity.{cid}") from exc
    return cat


def _rank_order(cat: Mapping[str, dict]) -> list[str]:
    """Capacity ids ordered smallest -> largest (non-GPU by ram/vcpu, then GPU)."""
    return sorted(
        cat,
        key=lambda c: (bool(cat[c].get("gpu")), cat[c]["ram_gib_min"], cat[c]["vcpu_min"]),
    )


def resolve_capacity(
    config: Config, task_profile: str | None = None, capacity_id: str | None = None
) -> str:
    cat = capacity_catalog(config)
    if capacity_id is not None:
        if capacity_id not in cat:
            raise DevenvError("invalid_input", f"unknown capacity id: {capacity_id}", path="capacity_id")
        return capacity_id
    if task_profile is None:
        raise DevenvError("invalid_input", "task_profile or capacity_id required")
    cid = (config.spec.get("task_profiles") or {}).get(task_profile)
    if cid is None:
        raise DevenvError("invalid_input", f"unknown task profile: {task_profile}", path="task_profile")
    if cid not in cat:
        raise DevenvError("invalid_input", f"task profile {task_profile} maps to undefined capacity {cid}")
    return cid


def cloud_skus(config: Config, capacity_id: str, provider: str | None = None) -> Any:
    cat = capacity_catalog(config)
    if capacity_id not in cat:
        raise DevenvError("invalid_input", f"unknown capacity id: {capacity_id}")
    cloud = cat[capacity_id].get("cloud") or {}
    if provider is None:
        return {p: list(cloud.get(p, [])) for p in PROVIDERS}
    if provider not in PROVIDERS:
        raise DevenvError("invalid_input", f"unknown cloud provider: {provider}")
    return list(cloud.get(provider, []))


@dataclass
class Placement:
    kind: str  # "local" | "cloud"
    capacity_id: str
    host_id: str | None
    reservation: dict
    cloud_skus: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "capacity_id": self.capacity_id,
            "host_id": self.host_id,
            "reservation": dict(self.reservation),
            "cloud_skus": {k: list(v) for k, v in self.cloud_skus.items()},
            "reasons": list(self.reasons),
        }


def _host_free(host: Host, cat: Mapping[str, dict], free: Mapping[str, Mapping[str, float]]) -> tuple[float, float] | None:
    """(vcpu, ram_gib) free on host; falls back to the host's capacity_pool; None if unknowable."""
    over = free.get(host.id, {})
    vcpu = over.get("vcpu", host.cpu_threads)
    ram = over.get("ram_gib", host.ram_gib)
    pool = cat.get(host.capacity_pool or "")
    if vcpu is None and pool:
        vcpu = pool["vcpu_min"]
    if ram is None and pool:
        ram = pool["ram_gib_min"]
    if vcpu is None or ram is None:
        return None
    return float(vcpu), float(ram)


def place(
    name: str | None,
    hosts: Iterable[Host],
    config: Config,
    *,
    capacity_id: str | None = None,
    required_roles: Iterable[str] | None = None,
    arches: Iterable[str] | None = None,
    orchestrator: str | None = None,
    free: Mapping[str, Mapping[str, float]] | None = None,
    cloud_enabled: bool = False,
) -> Placement:
    """Place work on the smallest host that fits, else cloud (if enabled), else dependency_fault.

    *name* is a task profile or a capacity id; *capacity_id* overrides it explicitly.
    The capacity class itself is never inflated (lint_smoke stays nano).
    """
    cat = capacity_catalog(config)
    profiles = config.spec.get("task_profiles") or {}
    if capacity_id is None and name is not None and name not in profiles and name in cat:
        capacity_id, name = name, None
    cid = resolve_capacity(config, task_profile=name, capacity_id=capacity_id)
    need = cat[cid]
    free = free or {}
    roles = set(required_roles or [])
    arch_set = set(arches or [])
    reservation = {
        "vcpu": need["vcpu_min"],
        "ram_gib": need["ram_gib_min"],
        "disk_gib": need.get("disk_gib_min", 10),
    }

    reasons: list[str] = []
    fits: list[tuple[float, float, str, Host]] = []
    for h in sorted(hosts, key=lambda x: x.id):
        if roles and not roles & set(h.roles):
            reasons.append(f"{h.id}: no required role")
        elif arch_set and h.arch not in arch_set:
            reasons.append(f"{h.id}: arch {h.arch} not in {sorted(arch_set)}")
        elif orchestrator and orchestrator not in h.capabilities.get("orchestrators", []):
            reasons.append(f"{h.id}: orchestrator {orchestrator} unsupported")
        elif need.get("gpu") and h.labels.get("gpu") != "true":
            reasons.append(f"{h.id}: no gpu")
        else:
            avail = _host_free(h, cat, free)
            if avail is None:
                reasons.append(f"{h.id}: free resources unknown")
            elif avail[0] < need["vcpu_min"] or avail[1] < need["ram_gib_min"]:
                reasons.append(f"{h.id}: free {avail[0]:g} vCPU/{avail[1]:g} GiB < {cid}")
            else:
                fits.append((avail[1], avail[0], h.id, h))

    if fits:
        fits.sort(key=lambda t: t[:3])  # best fit: least free RAM, then vCPU, then id
        chosen = fits[0][3]
        return Placement("local", cid, chosen.id, reservation, reasons=reasons)

    skus = cloud_skus(config, cid)
    if cloud_enabled:
        return Placement("cloud", cid, None, reservation, cloud_skus=skus, reasons=reasons)
    raise DevenvError(
        "dependency_fault",
        f"no host can satisfy capacity {cid}; cloud disabled "
        f"(equivalent SKUs: aws={skus['aws']}, azure={skus['azure']}, gcp={skus['gcp']})",
        retryable=False,
    )
