"""System-tier fixtures: opt-in live lab; offline dry-run paths always run.

Live paths require ``DEVENV_SYSTEM=1`` and ``config/devenv.local.yaml``.
Skips are explicit (``pytest -rs``); skipped ≠ passed.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LOCAL_YAML = ROOT / "config" / "devenv.local.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def system_opt_in() -> bool:
    return os.environ.get("DEVENV_SYSTEM", "").strip().lower() in ("1", "true", "yes")


def has_local_inventory() -> bool:
    return LOCAL_YAML.is_file()


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def require_live_lab() -> None:
    """Skip when the operator has not opted into live system matrix runs."""
    if not system_opt_in():
        pytest.skip("system live path opt-in: set DEVENV_SYSTEM=1")
    if not has_local_inventory():
        pytest.skip("system live path requires config/devenv.local.yaml")
