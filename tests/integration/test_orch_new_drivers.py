"""Light smoke: Task 7 drivers are registered and importable (skip if a sibling is missing)."""

from __future__ import annotations

import importlib

import pytest

from devenv.orchestrators import ORCHESTRATOR_MODULES, list_drivers

NEW = ["libvirt", "parallels", "qemu_bsd", "tart", "kubernetes", "proxmox", "cvm", "iacforge"]


def test_list_drivers_includes_new_names():
    assert set(NEW) <= set(list_drivers())


@pytest.mark.parametrize("name", NEW)
def test_new_driver_exports_driver(name):
    try:
        mod = importlib.import_module(ORCHESTRATOR_MODULES[name])
    except ModuleNotFoundError as e:
        pytest.skip(f"driver module not yet present: {e}")
    assert mod.DRIVER.name == name
    assert mod.EXAMPLES
