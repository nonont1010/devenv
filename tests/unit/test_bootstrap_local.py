"""Task 13: local bootstrap — example present, gitignored, loads as overlay."""

from __future__ import annotations

import subprocess
from pathlib import Path

from devenv.core.config import load_config

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "config" / "devenv.local.yaml.example"
LOCAL = ROOT / "config" / "devenv.local.yaml"


def test_local_example_exists_and_is_fictional() -> None:
    assert EXAMPLE.is_file()
    text = EXAMPLE.read_text()
    assert "example.invalid" in text or "fictional" in text.lower()
    assert "BEGIN " not in text
    assert "ghp_" not in text


def test_local_example_merges_over_committed_config() -> None:
    cfg = load_config(ROOT, local_path=EXAMPLE)
    assert cfg.has_local is True
    assert len(cfg.spec.get("hosts") or []) >= 4
    types = {h["host_type"] for h in cfg.spec["hosts"]}
    assert "linux_x86_vm_farm" in types
    assert "apple_silicon_workstation" in types


def test_gitignore_covers_devenv_local_yaml() -> None:
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert "config/devenv.local.yaml" in {ln.strip() for ln in lines}
    # Real local file (when present) must be ignored by git.
    if LOCAL.is_file():
        r = subprocess.run(
            ["git", "check-ignore", "-v", "config/devenv.local.yaml"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert r.returncode == 0, r.stderr
        assert "devenv.local.yaml" in r.stdout


def test_missing_local_warns_about_example() -> None:
    cfg = load_config(ROOT, local_path=ROOT / "no-such-local.yaml")
    assert cfg.has_local is False
    assert any("devenv.local.yaml.example" in w for w in cfg.warnings)
