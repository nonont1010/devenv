"""TC-24: BSD guest — ready handle (fake offline; live opt-in).

Offline path uses ``freebsd_qemu.make_test_driver`` with a FakeRunner that
reports ``ready``. Live provision requires ``DEVENV_SYSTEM=1``,
``config/devenv.local.yaml``, and ``DEVENV_WIN_DEVVM_ROOT``.
"""

from __future__ import annotations

import os

import pytest

from devenv.guests.freebsd_qemu import FreebsdQemuDriver, make_test_driver
from devenv.guests.types import GuestProvisionRequest
from devenv.orchestrators.runner import FakeRunner, RunResult


def _ready_handler(argv: list[str]) -> RunResult:
    joined = " ".join(argv)
    if "status" in argv:
        return RunResult(0, "running\nguest: DONE boot complete\n", "")
    if "wait" in argv or "provision" in joined or "destroy" in joined or "ssh" in argv:
        return RunResult(0, "ok\n", "")
    return RunResult(0, "ok\n", "")


def test_bsd_guest_ready_handle_offline() -> None:
    """Fake win-devvm: provision → wait_ready → status.phase == ready."""
    runner = FakeRunner(handler=_ready_handler, tools={"bash", "qemu-system-x86_64"})
    driver = make_test_driver(runner)
    req = GuestProvisionRequest(
        host_id="ci",
        name="freebsd-sys-offline",
        arch="amd64",
        distro="freebsd",
        role="dev",
        ram_mb=2048,
        vcpus=2,
        disk_gb=20,
        extra={"state_dir": "/tmp/devenv-bsd-sys-offline"},
    )
    handle = driver.provision(req)
    assert handle.driver == "freebsd_qemu"
    assert handle.name == "freebsd-sys-offline"
    driver.wait_ready(handle, timeout_s=5)
    st = driver.status(handle)
    assert st.phase == "ready"
    assert st.healthy is True
    driver.destroy(handle)
    driver.destroy(handle)  # idempotent


def test_bsd_guest_live_opt_in(require_live_lab) -> None:
    """Live FreeBSD guest boot — skipped unless system lab + win-devvm root."""
    root = os.environ.get("DEVENV_WIN_DEVVM_ROOT", "").strip()
    if not root:
        pytest.skip("DEVENV_WIN_DEVVM_ROOT unset (win-devvm checkout required for live BSD)")
    if not os.path.isdir(root):
        pytest.skip(f"DEVENV_WIN_DEVVM_ROOT is not a directory: {root}")

    driver = FreebsdQemuDriver()
    req = GuestProvisionRequest(
        host_id="local",
        name="freebsd-sys-live",
        arch="amd64",
        distro="freebsd",
        role="dev",
        ram_mb=2048,
        vcpus=2,
        disk_gb=20,
        extra={"timeout_s": 600},
    )
    handle = driver.provision(req)
    try:
        driver.wait_ready(handle, timeout_s=600)
        st = driver.status(handle)
        assert st.phase == "ready", st
        assert st.healthy is True
    finally:
        driver.destroy(handle, force=True)
