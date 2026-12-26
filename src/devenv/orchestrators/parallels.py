"""parallels driver: facade over the sibling ``win-devvm`` CLIs with ``HYPERVISOR=parallels``.

State lives under ``<workdir>/parallels/<target_id>/`` (``state.json`` + ``events.log``).
Scripts are resolved from ``DEVENV_WIN_DEVVM_ROOT`` (or the ``tool_root`` ctor arg) and run
through an injectable ``Runner``. Status is the hypervisor state from ``vm.sh status``
(``unknown`` when it cannot be read). See :class:`devenv.orchestrators.libvirt.VmFacadeDriver`."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from pathlib import Path

from .libvirt import ENV_WIN_ROOT, VmFacadeDriver, fake_vm_sh
from .runner import FakeRunner
from .types import ArtifactRef, DeployRequest


class ParallelsDriver(VmFacadeDriver):
    name = "parallels"
    maturity = "beta"
    platforms = frozenset({"darwin"})
    required_tools = frozenset({"prlctl"})
    default_guest = "windows11"
    hypervisor = "parallels"
    root_env = ENV_WIN_ROOT


DRIVER = ParallelsDriver()


def make_test_driver() -> ParallelsDriver:
    # check_platform=False: the shared contract test probes with os_family="linux" on every driver.
    return ParallelsDriver(FakeRunner(fake_vm_sh, tools={"prlctl", "bash"}), tool_root="/fake/win-devvm", check_platform=False)


# ---------------------------------------------------------------- EXAMPLES
def _build_examples() -> list[DeployRequest]:
    base = Path(tempfile.mkdtemp(prefix="devenv-parallels-ex-"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    wd = base / "work"
    art = ArtifactRef("vm_image", "windows11-base", "1.0.0", "sha256:" + "0" * 64)
    return [
        DeployRequest("ex-win", "localhost", art, {"vm_name": "ex-win", "guest": "windows11", "role": "dev"}, wd),
        DeployRequest("ex-win-big", "localhost", art, {"vm_name": "ex-win-big", "guest": "windows11", "ram_mb": 16384, "vcpus": 8, "disk_gb": 100}, wd),
        DeployRequest("ex-dry", "localhost", art, {"vm_name": "ex-dry"}, wd, dry_run=True),
    ]


EXAMPLES: list[DeployRequest] = _build_examples()
