"""TC-09, TC-CAP-01, TC-CAP-02: capacity catalog + smallest-fit scheduler."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.capacity import (
    capacity_catalog,
    cloud_skus,
    place,
    resolve_capacity,
)
from devenv.core.config import load_config
from devenv.core.errors import DevenvError
from devenv.core.hosts import build_hosts
from devenv.core.schema import validate_capacity

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def cfg():
    return load_config(ROOT, local_path=FIXTURE)


@pytest.fixture()
def hosts(cfg):
    return build_hosts(cfg).list()


def test_catalog_entries_validate_against_schema(cfg) -> None:
    cat = capacity_catalog(cfg)
    assert {"nano", "micro", "small", "medium", "large", "xlarge", "2xlarge", "gpu_small", "gpu_large"} == set(cat)
    for cid, prof in cat.items():
        validate_capacity({"id": cid, **prof})


def test_task_profile_resolution(cfg) -> None:
    assert resolve_capacity(cfg, task_profile="lint_smoke") == "nano"
    assert resolve_capacity(cfg, task_profile="compile_rust_large") == "large"
    assert resolve_capacity(cfg, task_profile="compile_release_matrix") == "xlarge"
    assert resolve_capacity(cfg, task_profile="ml_gpu") == "gpu_small"


def test_explicit_capacity_id_overrides_profile(cfg) -> None:
    assert resolve_capacity(cfg, task_profile="compile_rust_large", capacity_id="xlarge") == "xlarge"


def test_unknown_profile_or_capacity(cfg) -> None:
    with pytest.raises(DevenvError) as ei:
        resolve_capacity(cfg, task_profile="bogus")
    assert ei.value.code == "invalid_input"
    with pytest.raises(DevenvError):
        resolve_capacity(cfg, capacity_id="huge")
    with pytest.raises(DevenvError):
        resolve_capacity(cfg)


# TC-CAP-01
def test_cloud_sku_lists_from_config(cfg) -> None:
    skus = cloud_skus(cfg, "large")
    assert skus["aws"] and "m7i.xlarge" in skus["aws"]
    assert skus["azure"] and skus["gcp"]
    cap = resolve_capacity(cfg, task_profile="compile_rust_large")
    assert cloud_skus(cfg, cap, provider="aws")


def test_cloud_sku_unknown_provider(cfg) -> None:
    with pytest.raises(DevenvError):
        cloud_skus(cfg, "large", provider="oracle")


def test_cloud_skus_overridable_by_local_config(tmp_path: Path) -> None:
    local = tmp_path / "l.yaml"
    local.write_text("spec:\n  capacity:\n    large:\n      cloud:\n        aws: [custom.type]\n")
    c = load_config(ROOT, local_path=local)
    assert cloud_skus(c, "large", provider="aws") == ["custom.type"]
    assert capacity_catalog(c)["large"]["vcpu_min"] == 8  # deep-merged


# TC-09
def test_lint_smoke_selects_nano_not_xlarge(cfg, hosts) -> None:
    p = place("lint_smoke", hosts, cfg)
    assert p.capacity_id == "nano"
    assert p.kind == "local"
    assert p.reservation["ram_gib"] == 0.5


def test_smallest_fit_host_chosen(cfg, hosts) -> None:
    # unit_fast -> micro: fits everywhere; best-fit picks the smallest host (apple 48GiB
    # vs rolling w/ unknown ram -> pool 'medium'=8GiB).
    p = place("unit_fast", hosts, cfg)
    assert p.host_id == "linux-rolling-01"


def test_large_profile_skips_hosts_too_small(cfg, hosts) -> None:
    p = place("compile_rust_large", hosts, cfg)
    assert p.capacity_id == "large"
    # rolling workstation pool is 'medium' -> cannot host large; smallest fit among rest
    assert p.host_id == "apple-ws-01" or p.host_id == "proxmox-01"
    assert p.host_id != "linux-rolling-01"


def test_xlarge_best_fit_and_2xlarge_needs_farm(cfg, hosts) -> None:
    # proxmox (64 GiB/16 thr) is the smallest host that still fits xlarge
    assert place("compile_release_matrix", hosts, cfg).host_id == "proxmox-01"
    # 2xlarge (32 vCPU/64 GiB) only fits the farm
    assert place("lint_smoke", hosts, cfg, capacity_id="2xlarge").host_id == "linux-farm-01"


def test_required_roles_filter(cfg, hosts) -> None:
    p = place("control_plane_svc", hosts, cfg, required_roles=["control_plane"])
    assert p.host_id == "proxmox-01"


def test_arch_filter(cfg, hosts) -> None:
    p = place("integration", hosts, cfg, arches=["arm64"])
    assert p.host_id == "apple-ws-01"


def test_orchestrator_capability_filter(cfg, hosts) -> None:
    p = place("integration", hosts, cfg, orchestrator="parallels")
    assert p.host_id == "apple-ws-01"
    with pytest.raises(DevenvError) as ei:
        place("integration", hosts, cfg, orchestrator="nonexistent_orch")
    assert ei.value.code == "dependency_fault"


def test_capacity_id_accepted_directly(cfg, hosts) -> None:
    assert place("medium", hosts, cfg).capacity_id == "medium"
    assert place("lint_smoke", hosts, cfg, capacity_id="small").capacity_id == "small"


# TC-CAP-02
def test_insufficient_free_ram_is_typed_fault(cfg, hosts) -> None:
    free = {h.id: {"vcpu": 32, "ram_gib": 4} for h in hosts}
    with pytest.raises(DevenvError) as ei:
        place("compile_rust_large", hosts, cfg, free=free)
    assert ei.value.code == "dependency_fault"
    assert "large" in ei.value.message


def test_insufficient_free_ram_falls_back_to_cloud_when_enabled(cfg, hosts) -> None:
    free = {h.id: {"vcpu": 32, "ram_gib": 4} for h in hosts}
    p = place("compile_rust_large", hosts, cfg, free=free, cloud_enabled=True)
    assert p.kind == "cloud"
    assert p.host_id is None
    assert "m7i.xlarge" in p.cloud_skus["aws"]


def test_free_override_steers_choice(cfg, hosts) -> None:
    free = {"apple-ws-01": {"vcpu": 2, "ram_gib": 2}}
    p = place("compile_rust_large", hosts, cfg, free=free)
    assert p.host_id == "proxmox-01"


def test_gpu_requires_gpu_host(cfg, hosts) -> None:
    with pytest.raises(DevenvError):
        place("ml_gpu", hosts, cfg)
    p = place("ml_gpu", hosts, cfg, cloud_enabled=True)
    assert p.kind == "cloud" and p.cloud_skus["aws"]


def test_no_hosts(cfg) -> None:
    with pytest.raises(DevenvError) as ei:
        place("lint_smoke", [], cfg)
    assert ei.value.code == "dependency_fault"


def test_placement_to_dict_is_json_serialisable(cfg, hosts) -> None:
    import json

    json.dumps(place("integration", hosts, cfg).to_dict())
