"""TC-08 + TC-02: target schema and registry from committed config."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.config import load_config
from devenv.core.errors import DevenvError
from devenv.core.hosts import build_hosts
from devenv.core.schema import validate_target
from devenv.core.targets import SEED_TARGET_IDS, build_targets

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def _valid() -> dict:
    return {
        "id": "linux.amd64.docker",
        "kind": "container",
        "os": "linux",
        "arch": "amd64",
        "orchestrator": "docker",
        "preferred_host_types": ["linux_x86_vm_farm"],
    }


def test_valid_target() -> None:
    validate_target(_valid())


def test_empty_preferred_host_types_rejected() -> None:
    t = _valid()
    t["preferred_host_types"] = []
    with pytest.raises(DevenvError) as ei:
        validate_target(t)
    assert ei.value.code == "invalid_input"


def test_personal_hostname_as_host_type_rejected() -> None:
    t = _valid()
    t["preferred_host_types"] = ["some-personal-box"]
    with pytest.raises(DevenvError):
        validate_target(t)


def test_registry_has_all_seed_targets() -> None:
    reg = build_targets(load_config(ROOT, local_path=ROOT / "nonexistent.yaml"))
    ids = {t.id for t in reg.list()}
    assert SEED_TARGET_IDS <= ids
    assert "k8s.default" in ids and "windows.arm64.vm" in ids


def test_unknown_target() -> None:
    reg = build_targets(load_config(ROOT, local_path=FIXTURE))
    with pytest.raises(DevenvError) as ei:
        reg.get("plan9.mips.vm")
    assert ei.value.code == "unknown_target"


def test_hosts_for_target_uses_host_types() -> None:
    cfg = load_config(ROOT, local_path=FIXTURE)
    reg = build_targets(cfg)
    hosts = build_hosts(cfg)
    got = reg.hosts_for("linux.amd64.docker", hosts)
    assert [h.id for h in got] == ["linux-farm-01"]
    got = {h.id for h in reg.hosts_for("local.fs", hosts)}
    assert got == {"apple-ws-01", "linux-farm-01", "linux-rolling-01"}


def test_target_with_undefined_host_type_rejected(tmp_path: Path) -> None:
    local = tmp_path / "l.yaml"
    local.write_text(
        "spec:\n  targets:\n    - id: bad.target\n      kind: vm\n      os: linux\n"
        "      arch: amd64\n      orchestrator: libvirt\n      preferred_host_types: [ghost]\n"
    )
    with pytest.raises(DevenvError) as ei:
        build_targets(load_config(ROOT, local_path=local))
    assert ei.value.code == "invalid_input"


def test_default_task_profile_must_exist(tmp_path: Path) -> None:
    local = tmp_path / "l.yaml"
    local.write_text(
        "spec:\n  targets:\n    - id: bad.target\n      kind: vm\n      os: linux\n"
        "      arch: amd64\n      orchestrator: libvirt\n"
        "      preferred_host_types: [linux_x86_vm_farm]\n      default_task_profile: nope\n"
    )
    with pytest.raises(DevenvError) as ei:
        build_targets(load_config(ROOT, local_path=local))
    assert ei.value.code == "invalid_input"
