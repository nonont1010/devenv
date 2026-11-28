"""Driver registry: one line per driver module."""

from __future__ import annotations

import importlib

from .types import OrchestratorDriver, UnknownDriverError

ORCHESTRATOR_MODULES: dict[str, str] = {
    "local_fs": "devenv.orchestrators.local_fs",
    "docker": "devenv.orchestrators.docker",
    "libvirt": "devenv.orchestrators.libvirt",
    "parallels": "devenv.orchestrators.parallels",
    "qemu_bsd": "devenv.orchestrators.qemu_bsd",
    "tart": "devenv.orchestrators.tart",
    "kubernetes": "devenv.orchestrators.kubernetes",
    "proxmox": "devenv.orchestrators.proxmox",
    "cvm": "devenv.orchestrators.cvm",
    "iacforge": "devenv.orchestrators.iacforge",
}


def list_drivers() -> list[str]:
    return sorted(ORCHESTRATOR_MODULES)


def get_module(name: str):
    try:
        path = ORCHESTRATOR_MODULES[name]
    except (KeyError, TypeError):
        raise UnknownDriverError(
            f"unknown orchestrator driver {name!r}; known drivers: {', '.join(list_drivers())}"
        ) from None
    return importlib.import_module(path)


def get_driver(name: str) -> OrchestratorDriver:
    driver = get_module(name).DRIVER
    if getattr(driver, "name", None) != name:
        raise UnknownDriverError(f"driver module for {name!r} exports DRIVER named {driver.name!r}")
    return driver
