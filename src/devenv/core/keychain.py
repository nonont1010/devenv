"""OS keychain lookup for ``secret_refs`` that set ``keychain: true`` (read-only).

Items are stored by the user as service ``devenv``, account ``<secret_ref name>``:

* macOS: ``security add-generic-password -s devenv -a <name> -w``
* Linux: ``secret-tool store --label devenv service devenv account <name>``

Values are never logged or written to disk.
"""

from __future__ import annotations

import sys

from ..orchestrators.runner import Runner, SubprocessRunner

SERVICE = "devenv"


def lookup(name: str, *, runner: Runner | None = None, platform: str | None = None) -> str | None:
    """Return the stored secret, or None (no item, no tool, locked, unsupported platform)."""
    plat = platform or sys.platform
    if plat == "darwin":
        argv = ["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"]
    elif plat.startswith("linux"):
        argv = ["secret-tool", "lookup", "service", SERVICE, "account", name]
    else:
        return None
    run = runner or SubprocessRunner()
    try:
        r = run.run(argv, timeout_s=30)
    except OSError:
        return None
    if r.exit_code != 0:
        return None
    return r.stdout.removesuffix("\n") or None
