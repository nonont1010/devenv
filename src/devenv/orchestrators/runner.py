"""Injectable command runner (ADR 0003 pattern). Drivers never call subprocess directly."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Protocol


@dataclass(frozen=True)
class RunResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""


class Runner(Protocol):
    def which(self, tool: str) -> str | None: ...

    def run(
        self,
        argv: list[str],
        *,
        timeout_s: int = 120,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> RunResult: ...


class SubprocessRunner:
    """Real runner: argv list only, never a shell. 127 = not found, 124 = timeout."""

    def which(self, tool: str) -> str | None:
        return shutil.which(tool)

    def run(self, argv, *, timeout_s=120, cwd=None, env=None) -> RunResult:
        try:
            p = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                cwd=cwd,
                env=dict(env) if env is not None else None,
                check=False,
            )
        except FileNotFoundError as e:
            return RunResult(127, "", str(e))
        except subprocess.TimeoutExpired:
            return RunResult(124, "", f"timeout after {timeout_s}s")
        return RunResult(p.returncode, p.stdout, p.stderr)


class FakeRunner:
    """Scripted runner for tests. ``handler(argv)`` returns a RunResult."""

    def __init__(
        self,
        handler: Callable[[list[str]], RunResult] | None = None,
        tools: set[str] | frozenset[str] = frozenset({"docker"}),
    ) -> None:
        self.calls: list[list[str]] = []
        self.tools = set(tools)
        self._handler = handler or (lambda argv: RunResult(0, "ok", ""))

    def which(self, tool: str) -> str | None:
        return f"/fake/bin/{tool}" if tool in self.tools else None

    def run(self, argv, *, timeout_s=120, cwd=None, env=None) -> RunResult:
        self.calls.append(list(argv))
        return self._handler(list(argv))


class FakeDocker(FakeRunner):
    """Minimal in-memory docker CLI simulator (run/inspect/start/rm/logs/exec/version)."""

    def __init__(self, daemon_up: bool = True) -> None:
        super().__init__(self._dispatch)
        self.daemon_up = daemon_up
        self.containers: dict[str, dict] = {}

    def _dispatch(self, argv: list[str]) -> RunResult:
        import json

        if argv[0] != "docker":
            return RunResult(127, "", "not found")
        if not self.daemon_up:
            return RunResult(1, "", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock")
        cmd = argv[1]
        if cmd == "version":
            return RunResult(0, "24.0.0", "")
        if cmd == "run":
            name = argv[argv.index("--name") + 1]
            labels = {}
            for i, a in enumerate(argv):
                if a == "--label":
                    k, _, v = argv[i + 1].partition("=")
                    labels[k] = v
            if name in self.containers:
                return RunResult(125, "", f"Conflict. The container name /{name} is already in use")
            self.containers[name] = {"status": "running", "labels": labels, "exit": 0}
            return RunResult(0, f"{name}-cid\n", "")
        if cmd == "inspect":
            name = argv[-1]
            c = self.containers.get(name)
            if c is None:
                return RunResult(1, "[]", f"Error: No such object: {name}")
            doc = [{"Name": "/" + name, "Config": {"Labels": c["labels"]},
                    "State": {"Status": c["status"], "ExitCode": c["exit"]}}]
            return RunResult(0, json.dumps(doc), "")
        if cmd == "start":
            c = self.containers.get(argv[-1])
            if c is None:
                return RunResult(1, "", "No such container")
            c["status"] = "running"
            return RunResult(0, argv[-1], "")
        if cmd == "stop":
            c = self.containers.get(argv[-1])
            if c is None:
                return RunResult(1, "", f"Error response from daemon: No such container: {argv[-1]}")
            c["status"] = "exited"
            return RunResult(0, argv[-1], "")
        if cmd == "rm":
            name = argv[-1]
            if name not in self.containers:
                return RunResult(1, "", f"Error response from daemon: No such container: {name}")
            del self.containers[name]
            return RunResult(0, name, "")
        if cmd == "logs":
            if argv[-1] not in self.containers:
                return RunResult(1, "", "No such container")
            return RunResult(0, "line1\nline2\n", "")
        if cmd == "exec":
            if not any(a in self.containers for a in argv[2:]):
                return RunResult(1, "", "No such container")
            return RunResult(0, "exec-out", "")
        return RunResult(1, "", f"unsupported fake command {cmd}")
