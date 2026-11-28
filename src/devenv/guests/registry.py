"""Guest driver registry: one line per driver module."""

from __future__ import annotations

import importlib

from .types import GuestOSDriver, UnknownDriverError

GUEST_MODULES: dict[str, str] = {
    "linux_libvirt": "devenv.guests.linux_libvirt",
    "windows_libvirt": "devenv.guests.windows_libvirt",
    "windows_parallels": "devenv.guests.windows_parallels",
    "freebsd_qemu": "devenv.guests.freebsd_qemu",
    "openbsd_qemu": "devenv.guests.openbsd_qemu",
    "macos_tart": "devenv.guests.macos_tart",
    "linux_proxmox": "devenv.guests.linux_proxmox",
}


def list_drivers() -> list[str]:
    return sorted(GUEST_MODULES)


def get_module(name: str):
    try:
        path = GUEST_MODULES[name]
    except (KeyError, TypeError):
        raise UnknownDriverError(
            f"unknown guest driver {name!r}; known drivers: {', '.join(list_drivers())}"
        ) from None
    return importlib.import_module(path)


def get_driver(name: str) -> GuestOSDriver:
    driver = get_module(name).DRIVER
    if getattr(driver, "name", None) != name:
        raise UnknownDriverError(f"driver module for {name!r} exports DRIVER named {driver.name!r}")
    return driver
