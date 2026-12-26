"""Shared OrchestratorDriver contract; auto-discovers every registered driver."""

from __future__ import annotations

from dataclasses import replace

import pytest

from devenv.orchestrators import ORCHESTRATOR_MODULES, ConfigError, HostRecord, get_module
from devenv.orchestrators.types import (
    DeployRequest, DeployResult, DeploymentHandle, DeploymentStatus, ExecResult, OrchestratorError,
    OrchestratorDriver, PHASES, TARGET_KINDS,
)

DRIVERS = sorted(ORCHESTRATOR_MODULES)


@pytest.fixture(params=DRIVERS)
def mod(request):
    return get_module(request.param)


@pytest.fixture
def driver(mod):
    factory = getattr(mod, "make_test_driver", None)
    return factory() if factory else mod.DRIVER


def test_discovery_nonempty():
    assert DRIVERS


def test_module_exports(mod):
    assert isinstance(mod.DRIVER, OrchestratorDriver)
    d = mod.DRIVER
    assert d.name in ORCHESTRATOR_MODULES
    assert d.maturity in {"stable", "beta", "scaffold"}
    assert d.target_kinds and d.target_kinds <= TARGET_KINDS
    assert isinstance(d.platforms, frozenset) and d.platforms
    assert isinstance(d.required_tools, frozenset)
    assert mod.EXAMPLES, "driver must expose EXAMPLES"
    assert all(isinstance(e, DeployRequest) for e in mod.EXAMPLES)
    assert len(mod.EXAMPLES) >= len(d.target_kinds)


def test_doctor_returns_list_of_str(driver):
    # Probe with a platform the driver claims to support (not hard-coded linux).
    os_family = sorted(driver.platforms)[0]
    out = driver.doctor(HostRecord("h1", os_family, tools=frozenset()))
    assert isinstance(out, list) and all(isinstance(x, str) for x in out)
    if driver.required_tools:
        assert out, "missing required tools must be reported, not silently skipped"
    ready = driver.doctor(HostRecord("h1", os_family, tools=driver.required_tools))
    assert ready == []


def test_lifecycle_for_every_example(mod, driver, tmp_path):
    if driver.maturity == "scaffold":
        pytest.skip("scaffold: full lifecycle not required")
    for i, ex in enumerate(mod.EXAMPLES):
        req = replace(ex, workdir=tmp_path / f"wd{i}")
        r1 = driver.deploy(req)
        assert isinstance(r1, DeployResult)
        h = r1.handle
        assert isinstance(h, DeploymentHandle)
        assert (h.orchestrator, h.target_id, h.host_id) == (driver.name, req.target_id, req.host_id)
        assert h.id and h.created_at.endswith("Z")
        assert isinstance(r1.warnings, tuple)

        r2 = driver.deploy(req)  # idempotent
        assert r2.handle == h

        if req.dry_run:
            assert r1.warnings, "dry-run must say so"
            driver.destroy(h)  # still safe
            continue

        st = driver.status(h)
        assert isinstance(st, DeploymentStatus)
        assert st.phase in PHASES
        assert (st.phase, st.healthy) == getattr(mod, "DEPLOYED_STATUS", ("running", True))
        assert isinstance(driver.logs(h, tail=5), str)
        res = driver.exec(h, ["echo", "hi"], timeout_s=5)
        assert isinstance(res, ExecResult) and isinstance(res.exit_code, int)

        driver.destroy(h)
        driver.destroy(h)  # idempotent
        driver.destroy(h, force=True)
        assert driver.status(h).healthy is False


def test_scaffold_deploy_dry_or_raises(mod, driver, tmp_path):
    if driver.maturity != "scaffold":
        pytest.skip("not a scaffold driver")
    for i, ex in enumerate(mod.EXAMPLES):
        req = replace(ex, workdir=tmp_path / f"wd{i}", dry_run=True)
        try:
            res = driver.deploy(req)
        except OrchestratorError:
            continue  # typed refusal is acceptable for scaffolds
        assert isinstance(res, DeployResult)
        assert res.warnings, "scaffold dry-run must say so"


def test_unknown_config_key_rejected(mod, driver, tmp_path):
    ex = mod.EXAMPLES[0]
    bad = replace(ex, config={**ex.config, "definitely_not_a_key": 1}, workdir=tmp_path)
    with pytest.raises(ConfigError):
        driver.deploy(bad)
