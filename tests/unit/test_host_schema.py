"""TC-07: host schema boundaries + host registry from host_type templates."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.config import load_config
from devenv.core.errors import DevenvError
from devenv.core.hosts import HostRegistry, build_hosts
from devenv.core.schema import validate_host

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def _valid() -> dict:
    return {
        "id": "apple-ws-01",
        "host_type": "apple_silicon_workstation",
        "os_family": "macos",
        "arch": "arm64",
        "roles": ["workstation"],
        "reach": {"ssh": "local"},
        "capabilities": {
            "hypervisors": ["tart"],
            "container_engines": ["docker"],
            "orchestrators": ["local_fs"],
        },
    }


def test_valid_host_passes() -> None:
    validate_host(_valid())


@pytest.mark.parametrize("bad", ["Apple", "1abc", "has_underscore", "", "a" * 33, "../x"])
def test_invalid_host_id_is_invalid_input(bad: str) -> None:
    rec = _valid()
    rec["id"] = bad
    with pytest.raises(DevenvError) as ei:
        validate_host(rec)
    assert ei.value.code == "invalid_input"
    assert "id" in (ei.value.path or "")


def test_missing_host_type_rejected() -> None:
    rec = _valid()
    del rec["host_type"]
    with pytest.raises(DevenvError) as ei:
        validate_host(rec)
    assert ei.value.code == "invalid_input"


def test_registry_from_fixture_has_four_host_types() -> None:
    cfg = load_config(ROOT, local_path=FIXTURE)
    reg = build_hosts(cfg)
    assert isinstance(reg, HostRegistry)
    assert {h.host_type for h in reg.list()} == {
        "apple_silicon_workstation",
        "linux_x86_vm_farm",
        "linux_rolling_workstation",
        "proxmox_control_plane",
    }
    farm = reg.get("linux-farm-01")
    assert farm.os_family == "linux"
    assert farm.arch == "amd64"
    assert "libvirt" in farm.capabilities["hypervisors"]
    assert farm.capacity_pool == "xlarge"  # inherited from template
    for h in reg.list():
        validate_host(h.to_dict())


def test_unknown_host_id() -> None:
    reg = build_hosts(load_config(ROOT, local_path=FIXTURE))
    with pytest.raises(DevenvError) as ei:
        reg.get("nope-01")
    assert ei.value.code == "unknown_host"


def test_host_type_not_in_config_rejected(tmp_path: Path) -> None:
    local = tmp_path / "l.yaml"
    local.write_text(
        "spec:\n  hosts:\n    - id: x-01\n      host_type: mystery\n      reach: {ssh: local}\n"
    )
    with pytest.raises(DevenvError) as ei:
        build_hosts(load_config(ROOT, local_path=local))
    assert ei.value.code == "invalid_input"
    assert "mystery" in ei.value.message


def test_duplicate_host_id_rejected(tmp_path: Path) -> None:
    local = tmp_path / "l.yaml"
    host = "    - id: dup-01\n      host_type: linux_x86_vm_farm\n      reach: {ssh: local}\n"
    local.write_text("spec:\n  hosts:\n" + host + host)
    with pytest.raises(DevenvError) as ei:
        build_hosts(load_config(ROOT, local_path=local))
    assert ei.value.code == "invalid_input"


def test_missing_local_inventory_gives_empty_registry_and_warning(tmp_path: Path) -> None:
    cfg = load_config(ROOT, local_path=tmp_path / "absent.yaml")
    assert build_hosts(cfg).list() == []
    assert any("local" in w for w in cfg.warnings)


def test_local_arch_override() -> None:
    cfg = load_config(ROOT, local_path=FIXTURE)
    cfg.data["spec"]["hosts"][2]["arch"] = "arm64"
    assert build_hosts(cfg).get("linux-rolling-01").arch == "arm64"
