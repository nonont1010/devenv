import pytest

from devenv.orchestrators import (
    ORCHESTRATOR_MODULES, UnknownDriverError, get_driver, list_drivers,
)


ALL_DRIVERS = [
    "local_fs", "docker", "libvirt", "parallels", "qemu_bsd",
    "tart", "kubernetes", "proxmox", "cvm", "iacforge",
]


def test_known_drivers_registered():
    assert set(ALL_DRIVERS) == set(ORCHESTRATOR_MODULES)
    assert len(ALL_DRIVERS) == 10
    assert list_drivers() == sorted(ORCHESTRATOR_MODULES)


@pytest.mark.parametrize("name", ALL_DRIVERS)
def test_get_driver(name):
    assert get_driver(name).name == name


@pytest.mark.parametrize("bad", ["nope", "", "../etc/passwd", "DOCKER", None])
def test_unknown_driver_clear_error(bad):
    with pytest.raises(UnknownDriverError) as ei:
        get_driver(bad)  # type: ignore[arg-type]
    msg = str(ei.value)
    assert "unknown orchestrator driver" in msg and "local_fs" in msg and "docker" in msg


def test_registry_mismatch_detected(monkeypatch):
    monkeypatch.setitem(ORCHESTRATOR_MODULES, "docker2", "devenv.orchestrators.docker")
    with pytest.raises(UnknownDriverError):
        get_driver("docker2")
