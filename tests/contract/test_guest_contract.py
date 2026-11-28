"""TC-21: shared GuestOSDriver contract; auto-discovers every registered guest module."""

from __future__ import annotations

import pytest

from devenv.guests import DependencyFault, GUEST_MODULES, get_module
from devenv.guests.types import (
    ExecResult, GuestHandle, GuestOSDriver, GuestProvisionRequest, GuestStatus, PHASES,
)

DRIVERS = sorted(GUEST_MODULES)
MATURITIES = {"stable", "beta", "scaffold"}


@pytest.fixture(params=DRIVERS)
def mod(request):
    return get_module(request.param)


@pytest.fixture
def driver(mod):
    factory = getattr(mod, "make_test_driver", None)
    assert factory, f"{mod.__name__} must expose make_test_driver() for offline contract tests"
    return factory()


def test_discovery_nonempty():
    assert len(DRIVERS) == 7


def test_module_exports(mod):
    d = mod.DRIVER
    assert isinstance(d, GuestOSDriver)
    assert d.name in GUEST_MODULES
    assert d.maturity in MATURITIES
    assert isinstance(d.os, str) and d.os
    assert isinstance(d.arches, frozenset) and d.arches
    assert isinstance(d.host_backends, frozenset) and d.host_backends
    assert mod.EXAMPLES, "driver must expose EXAMPLES"
    assert all(isinstance(e, GuestProvisionRequest) for e in mod.EXAMPLES)


def test_scaffold_provision_raises(mod, driver):
    if mod.DRIVER.maturity != "scaffold":
        pytest.skip("not a scaffold driver")
    with pytest.raises(DependencyFault):
        driver.provision(mod.EXAMPLES[0])


def test_lifecycle(mod, driver):
    if driver.maturity == "scaffold":
        pytest.skip("scaffold: full lifecycle not required")
    for ex in mod.EXAMPLES:
        h = driver.provision(ex)
        assert isinstance(h, GuestHandle)
        assert (h.driver, h.host_id, h.name) == (driver.name, ex.host_id, ex.name)
        assert driver.wait_ready(h, timeout_s=5) is None
        st = driver.status(h)
        assert isinstance(st, GuestStatus)
        assert st.phase in PHASES and isinstance(st.healthy, bool)
        res = driver.ssh(h, ["true"])
        assert isinstance(res, ExecResult) and isinstance(res.exit_code, int)
        driver.destroy(h)
        driver.destroy(h)  # idempotent
