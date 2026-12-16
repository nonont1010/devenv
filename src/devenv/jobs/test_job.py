"""Standalone ``test``: run ``scripts/verify.sh`` tiers and return the gate line."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from devenv.core.errors import DevenvError
from devenv.orchestrators.runner import RunResult, SubprocessRunner

RunFn = Callable[..., RunResult]
_PASS_RE = re.compile(r"^PASS\b", re.MULTILINE)
_FAIL_RE = re.compile(r"^FAIL\b", re.MULTILINE)


def _gate_line(text: str) -> str | None:
    for pattern in (_PASS_RE, _FAIL_RE):
        m = pattern.search(text)
        if m:
            end = text.find("\n", m.start())
            return text[m.start() : end if end != -1 else None].strip()
    return None


def run_test(
    *,
    root: Path,
    tier: str | None = None,
    quick: bool = False,
    only: list[str] | None = None,
    runner: Any | None = None,
    timeout_s: int = 3600,
) -> dict[str, Any]:
    """Invoke ``scripts/verify.sh`` and return ``{passed, line, exit_code, argv}``."""
    root = Path(root)
    script = root / "scripts" / "verify.sh"
    if not script.is_file():
        raise DevenvError("missing_tool", f"verify script not found: {script}", path="root")

    argv = [str(script)]
    if quick:
        argv.append("--quick")
    elif tier:
        if not isinstance(tier, str) or not tier.strip():
            raise DevenvError("invalid_input", "tier must be a non-empty string", path="tier")
        argv.extend(["--tier", tier.strip()])
    if only:
        if not isinstance(only, list) or not all(isinstance(x, str) and x for x in only):
            raise DevenvError("invalid_input", "only must be a list of non-empty strings", path="only")
        argv.append("--only")
        argv.extend(only)

    run: RunFn
    if runner is None:
        run = SubprocessRunner().run
    elif hasattr(runner, "run"):
        run = runner.run
    else:
        run = runner

    result = run(argv, cwd=root, timeout_s=timeout_s, env=None)
    combined = f"{result.stdout}\n{result.stderr}"
    line = _gate_line(combined)
    passed = bool(line and line.startswith("PASS") and result.exit_code == 0)
    if line is None:
        # Skipped≠passed: no PASS/FAIL line is a failure for the standalone test command.
        line = "FAIL 0/0: verify gate did not report PASS/FAIL (skipped≠passed)"
        passed = False
    return {
        "passed": passed,
        "line": line,
        "exit_code": result.exit_code,
        "argv": argv,
        "quick": quick,
        "tier": tier,
        "only": only,
    }
