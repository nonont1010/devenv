"""Execute a PipelineSpec. verify_script stages are gated on a ``PASS`` line (TC-06)."""

from __future__ import annotations

import json
import os
import re
import shlex
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from devenv.core.errors import DevenvError
from devenv.orchestrators.runner import RunResult, SubprocessRunner

from .load import load_pipeline
from .types import FAILED, PASSED, SKIPPED, PipelineReport, StageResult

DEFAULT_TIMEOUT_S = 3600
_PASS_RE = re.compile(r"^PASS\b", re.MULTILINE)
_OPTIONAL = frozenset({"sign", "publish", "deploy"})
_DETAIL_MAX = 200
NO_PASS_DETAIL = "verify gate did not report PASS (skipped≠passed)"

RunFn = Callable[..., RunResult]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _find_root(path: Path) -> Path:
    start = path.resolve().parent
    for p in (start, *start.parents):
        if (p / ".git").exists():
            return p
    return start


def _one_line(s: str) -> str:
    for line in s.splitlines():
        if line.strip():
            return line.strip()[:_DETAIL_MAX]
    return ""


def _tail(res: RunResult) -> str:
    return _one_line("\n".join(reversed((res.stdout + "\n" + res.stderr).splitlines()))) or ""


def _pass_line(res: RunResult) -> str | None:
    for text in (res.stdout, res.stderr):
        m = _PASS_RE.search(text)
        if m:
            end = text.find("\n", m.start())
            return text[m.start() : end if end != -1 else None].strip()[:_DETAIL_MAX]
    return None


def _resolve_runner(runner: Any) -> RunFn:
    if runner is None:
        runner = SubprocessRunner()
    return runner.run if hasattr(runner, "run") else runner


def _execute(stage: dict, run: RunFn, root: Path) -> StageResult:
    name, typ = stage["name"], stage["type"]
    res = StageResult(name, typ, FAILED, started_at=_now())
    verify = stage.get("verify")
    command = stage.get("command")
    gated = typ == "verify_script" or bool(verify)
    cmd = verify or command

    def done(status: str, detail: str, code: int | None = None) -> StageResult:
        res.status, res.detail, res.exit_code = status, detail, code
        res.finished_at = _now()
        return res

    if not cmd:
        if typ in _OPTIONAL:
            return done(SKIPPED, "not configured in v1")
        return done(FAILED, "invalid_input: stage requires 'verify' or 'command'")
    try:
        argv = shlex.split(cmd)
    except ValueError as exc:
        return done(FAILED, f"invalid_input: bad command: {exc}")
    if not argv:
        return done(FAILED, "invalid_input: empty command")

    timeout_s = int(stage.get("timeout_s", DEFAULT_TIMEOUT_S))
    r = run(argv, cwd=root, timeout_s=timeout_s, env=dict(os.environ))
    if r.exit_code == 124:
        return done(FAILED, f"timeout after {timeout_s}s", r.exit_code)
    if r.exit_code != 0:
        return done(FAILED, _tail(r) or f"exit {r.exit_code}", r.exit_code)
    if gated:
        line = _pass_line(r)
        if line is None:
            return done(FAILED, NO_PASS_DETAIL, r.exit_code)
        return done(PASSED, line, r.exit_code)
    return done(PASSED, _one_line(r.stdout) or "ok", r.exit_code)


def _state_dir(workdir: Path, name: str) -> Path:
    return Path(workdir) / "pipelines" / name


def run_pipeline(
    path: Path,
    *,
    root: Path | None = None,
    workdir: Path | None = None,
    runner: Callable | Any | None = None,
    stop_on_fail: bool = True,
) -> PipelineReport:
    path = Path(path)
    doc = load_pipeline(path)
    name = doc["metadata"]["name"]
    root = Path(root) if root is not None else _find_root(path)
    workdir = Path(workdir) if workdir is not None else root / "target" / "devenv"
    run = _resolve_runner(runner)

    sdir = _state_dir(workdir, name)
    sdir.mkdir(parents=True, exist_ok=True)
    events = sdir / "events.log"

    def log(msg: str) -> None:
        with events.open("a") as f:
            f.write(f"{_now()} {msg}\n")

    report = PipelineReport(name, started_at=_now())
    log(f"pipeline start name={name}")
    for stage in doc["spec"]["stages"]:
        log(f"stage start name={stage['name']} type={stage['type']}")
        sr = _execute(stage, run, root)
        report.stages.append(sr)
        log(f"stage end name={sr.name} status={sr.status} exit={sr.exit_code} detail={sr.detail}")
        if not sr.ok and stop_on_fail:
            break
    report.finished_at = _now()
    log(f"pipeline end name={name} ok={report.ok}")
    (sdir / "state.json").write_text(json.dumps(report.to_dict(), indent=2) + "\n")
    return report


def pipeline_status(name: str, *, workdir: Path) -> dict:
    state = _state_dir(workdir, name) / "state.json"
    try:
        return json.loads(state.read_text())
    except (OSError, ValueError):
        return {"name": name, "status": "unknown", "ok": None, "stages": []}
