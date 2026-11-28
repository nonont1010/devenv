"""SSH remote runner wrapping subprocess ``ssh`` (argv lists only, no local shell)."""

from __future__ import annotations

import os
import shlex

from devenv.core.errors import DevenvError
from devenv.orchestrators.runner import RunResult, SubprocessRunner

_REMOTE_PATH = '$HOME/.cargo/bin:$HOME/.local/bin:$HOME/sdk/go/bin:$HOME/.dotnet:$PATH'


class SshRemoteRunner:
    """Runs argv on ``host.reach['ssh']``; ``local`` runs via a local subprocess."""

    def __init__(self, host, *, local: SubprocessRunner | None = None, ssh_bin: str = "ssh") -> None:
        self.host_id = host.id
        self.target = str((host.reach or {}).get("ssh") or "")
        if not self.target:
            raise DevenvError("invalid_input", f"host {host.id}: reach.ssh is not set", path="reach.ssh")
        self._local = local or SubprocessRunner()
        self._ssh_bin = ssh_bin

    @property
    def is_local(self) -> bool:
        return self.target == "local"

    def ssh_argv(self, argv: list[str]) -> list[str]:
        cmd = [self._ssh_bin, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
        key = os.environ.get("DEVENV_SSH_KEY_PATH")
        if key:
            cmd += ["-i", key, "-o", "IdentitiesOnly=yes"]
        cmd += [self.target, "--", shlex.join(argv)]
        return cmd

    def run(self, argv: list[str], *, timeout_s: int = 600) -> RunResult:
        if self.is_local:
            return self._local.run(argv, timeout_s=timeout_s)
        res = self._local.run(self.ssh_argv(argv), timeout_s=timeout_s)
        self._map_ssh_failure(res)
        return res

    def which_remote(self, tool: str) -> str | None:
        script = f'export PATH="{_REMOTE_PATH}"; command -v {shlex.quote(tool)}'
        res = self.run(["bash", "-lc", script], timeout_s=30)
        out = res.stdout.strip().splitlines()
        return out[-1] if res.exit_code == 0 and out else None

    def _map_ssh_failure(self, res: RunResult) -> None:
        if res.exit_code == 127 and "ssh" in res.stderr.lower():
            raise DevenvError("missing_tool", "ssh client not found on PATH")
        if res.exit_code != 255:
            return
        err = res.stderr.lower()
        if "permission denied" in err:
            raise DevenvError(
                "authz", f"SSH publickey denied for {self.target}", path="reach.ssh", retryable=True
            )
        raise DevenvError(
            "dependency_fault", f"SSH unreachable: {self.target}", path="reach.ssh", retryable=True
        )
