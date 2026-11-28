"""TC-11 + doctor: missing tools, unsupported platform."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.config import load_config
from devenv.core.doctor import doctor, require_orchestrator
from devenv.core.errors import DevenvError
from devenv.core.hosts import build_hosts

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


@pytest.fixture()
def reg():
    return build_hosts(load_config(ROOT, local_path=FIXTURE))


def test_all_tools_present(reg) -> None:
    rep = doctor(reg.get("linux-farm-01"), which=lambda t: f"/usr/bin/{t}")
    assert rep.missing_tools == []
    assert rep.ok


def test_missing_tools_listed_sorted_unique(reg) -> None:
    present = {"docker"}
    rep = doctor(reg.get("linux-farm-01"), which=lambda t: t if t in present else None)
    assert "virsh" in rep.missing_tools
    assert "docker" not in rep.missing_tools
    assert rep.missing_tools == sorted(set(rep.missing_tools))
    assert not rep.ok


def test_apple_host_expects_parallels_and_tart(reg) -> None:
    rep = doctor(reg.get("apple-ws-01"), which=lambda t: None)
    assert {"prlctl", "tart", "docker"} <= set(rep.missing_tools)


def test_extra_required_tools(reg) -> None:
    rep = doctor(reg.get("linux-farm-01"), which=lambda t: "/x" if t != "cargo" else None,
                 extra_tools=["cargo"])
    assert rep.missing_tools == ["cargo"]


def test_report_to_dict(reg) -> None:
    d = doctor(reg.get("proxmox-01"), which=lambda t: None).to_dict()
    assert d["host"] == "proxmox-01"
    assert isinstance(d["missing_tools"], list) and d["ok"] is False


def test_default_which_is_shutil(reg) -> None:
    # real PATH: python is certainly available; sanity check no crash and list of str
    rep = doctor(reg.get("linux-farm-01"))
    assert all(isinstance(t, str) for t in rep.missing_tools)


# TC-11
def test_parallels_on_farm_host_is_unsupported_platform(reg) -> None:
    with pytest.raises(DevenvError) as ei:
        require_orchestrator(reg.get("linux-farm-01"), "parallels")
    assert ei.value.code == "unsupported_platform"


def test_supported_orchestrator_ok(reg) -> None:
    require_orchestrator(reg.get("apple-ws-01"), "parallels")
    require_orchestrator(reg.get("linux-farm-01"), "libvirt")
