"""qemu_bsd driver: facade over the sibling ``win-devvm`` CLIs with ``GUEST=freebsd``.

OpenBSD is a scaffold only: pass ``guest="openbsd"`` once the backend scripts support it
(nothing here is OpenBSD-specific). State lives under ``<workdir>/qemu_bsd/<target_id>/``
(``state.json`` + ``events.log``). Scripts are resolved from ``DEVENV_WIN_DEVVM_ROOT`` (or
the ``tool_root`` ctor arg) and run through an injectable ``Runner``. Status is the
hypervisor state from ``vm.sh status`` (``unknown`` when it cannot be read).
See :class:`devenv.orchestrators.libvirt.VmFacadeDriver`."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from pathlib import Path

from .libvirt import ENV_WIN_ROOT, VmFacadeDriver, fake_vm_sh
from .runner import FakeRunner
from .types import ArtifactRef, DeployRequest


class QemuBsdDriver(VmFacadeDriver):
    name = "qemu_bsd"
    maturity = "beta"
    platforms = frozenset({"linux", "darwin"})
    required_tools = frozenset({"qemu-system-x86_64"})
    default_guest = "freebsd"
    hypervisor = "libvirt"
    root_env = ENV_WIN_ROOT


DRIVER = QemuBsdDriver()


def make_test_driver() -> QemuBsdDriver:
    # check_platform=False: the shared contract test probes with os_family="linux" on every driver.
    return QemuBsdDriver(FakeRunner(fake_vm_sh, tools={"qemu-system-x86_64", "bash"}), tool_root="/fake/win-devvm", check_platform=False)


# ---------------------------------------------------------------- EXAMPLES
def _build_examples() -> list[DeployRequest]:
    base = Path(tempfile.mkdtemp(prefix="devenv-qemu_bsd-ex-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    wd = base / "work"
    art = ArtifactRef("vm_image", "freebsd-base", "1.0.0", "sha256:" + "0" * 64)
    return [
        DeployRequest("ex-freebsd", "localhost", art, {"vm_name": "ex-freebsd", "guest": "freebsd", "role": "dev"}, wd),
        DeployRequest("ex-freebsd-big", "localhost", art, {"vm_name": "ex-freebsd-big", "ram_mb": 8192, "vcpus": 4, "disk_gb": 60}, wd),
        DeployRequest("ex-dry", "localhost", art, {"vm_name": "ex-dry"}, wd, dry_run=True),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
