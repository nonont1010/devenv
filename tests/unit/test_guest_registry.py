"""Guest registry: names, unknown-driver error, get_driver round-trip."""

import pytest

from devenv.guests import GUEST_MODULES, UnknownDriverError, get_driver, get_module, list_drivers

EXPECTED = [
    "freebsd_qemu", "linux_libvirt", "linux_proxmox", "macos_tart",
    "openbsd_qemu", "windows_libvirt", "windows_parallels",
]


def test_list_drivers_expected_seven():
    assert list_drivers() == EXPECTED
    assert sorted(GUEST_MODULES) == EXPECTED


def test_unknown_name_raises():
    with pytest.raises(UnknownDriverError) as ei:
        get_driver("nope")
    assert "nope" in str(ei.value) and "linux_libvirt" in str(ei.value)
    with pytest.raises(UnknownDriverError):
        get_module("nope")


def test_get_driver_linux_libvirt_name():
    assert get_driver("linux_libvirt").name == "linux_libvirt"


@pytest.mark.parametrize("name", EXPECTED)
def test_every_driver_module_imports_and_names_match(name):
    # No skip/xfail: a missing or mismatched module must fail loudly.
    assert get_driver(name).name == name
