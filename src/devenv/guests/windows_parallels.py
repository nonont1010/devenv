"""windows_parallels driver: delegates to the ``win-devvm`` CLIs with ``HYPERVISOR=parallels``.

Shares its implementation with :mod:`devenv.guests.windows_libvirt` (same CLIs, same
tool-root resolution via ``tool_root`` / ``DEVENV_WIN_DEVVM_ROOT`` -> :class:`MissingToolError`).

Parallels specifics: the guest has no host port-forward; ``vm.sh`` resolves the guest's DHCP
IP and SSHes to port 22. The handle's ``ssh_endpoint`` is therefore a placeholder
(``127.0.0.1:<SSH_PORT|2222>``, or ``req.extra['ssh_endpoint']`` when the caller knows the
real ``<ip>:22``); use :meth:`ssh` / :meth:`push` / :meth:`pull` rather than the endpoint.
checkpoint/rollback are unsupported by win-devvm and raise :class:`ConfigError`.
"""

from __future__ import annotations

from ..orchestrators.runner import FakeRunner, Runner
from .types import GuestProvisionRequest
from .windows_libvirt import WindowsDevvmDriver


class WindowsParallelsDriver(WindowsDevvmDriver):
    name = "windows_parallels"
    os = "windows"
    arches = frozenset({"arm64"})
    host_backends = frozenset({"parallels"})
    maturity = "stable"
    hypervisor = "parallels"


DRIVER = WindowsParallelsDriver()

EXAMPLES: list[GuestProvisionRequest] = [
    GuestProvisionRequest(
        host_id="local", name="win-example-prl", arch="arm64", distro="windows11", role=None,
        ram_mb=8192, vcpus=4, disk_gb=120,
    ),
]


def make_test_driver(runner: Runner | None = None) -> WindowsParallelsDriver:
    """Driver wired to a FakeRunner (or the given runner) with tool_root ``/fake/win-devvm``."""
    return WindowsParallelsDriver(runner or FakeRunner(tools={"bash"}), tool_root="/fake/win-devvm")
