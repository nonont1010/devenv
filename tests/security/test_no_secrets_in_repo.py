"""TC-SEC-01 / TC-SEC-04 / Global constraint 2: secrets and lab names stay out of the repo."""

from __future__ import annotations

import fnmatch
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PATTERNS = {
    "pem_private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_pat": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
}

# Paths that are gitignored / never committed (mirrors .gitignore intent).
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", ".mypy_cache"}
SKIP_FILES = ("config/devenv.local.yaml", ".env", "*.pem", "*kubeconfig*")

# Real lab names, assembled so this file does not itself contain them.
LAB_NAMES = ["big" + "mac", "mon" + "ster", "o" + "m1", "p" + "ve"]
# Committed locations that must stay generic (spec/ and docs/ may discuss inventory).
GENERIC_PATHS = ("config/devenv.yaml", "tests/fixtures", "src", ".env.example")


def _candidate_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"],
            capture_output=True, text=True, check=True,
        ).stdout.split("\n")
        return [root / p for p in out if p and (root / p).is_file()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    files = []
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if not p.is_file() or SKIP_DIRS & set(rel.parts):
            continue
        r = rel.as_posix()
        if any(fnmatch.fnmatch(r, g) or fnmatch.fnmatch(rel.name, g) for g in SKIP_FILES):
            continue
        files.append(p)
    return files


def scan_text(text: str) -> list[str]:
    return [name for name, rx in PATTERNS.items() if rx.search(text)]


def scan_tree(root: Path) -> list[tuple[str, str]]:
    hits = []
    for f in _candidate_files(root):
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for name in scan_text(text):
            hits.append((f.relative_to(root).as_posix(), name))
    return hits


def lab_name_hits(root: Path) -> list[tuple[str, str]]:
    rx = re.compile(r"\b(" + "|".join(LAB_NAMES) + r")\b", re.I)
    hits = []
    for f in _candidate_files(root):
        rel = f.relative_to(root).as_posix()
        if not any(rel == g or rel.startswith(g + "/") for g in GENERIC_PATHS):
            continue
        if "__pycache__" in rel or rel.endswith((".pyc", ".typed")):
            continue
        m = rx.search(f.read_text(errors="ignore"))
        if m:
            hits.append((rel, m.group(1)))
    return hits


def test_scanner_detects_planted_secrets(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("-----BEGIN " + "OPENSSH PRIVATE KEY-----\nxx\n")
    (tmp_path / "b.txt").write_text("k=" + "AKIA" + "ABCDEFGHIJKLMNOP")
    (tmp_path / "c.txt").write_text("t=" + "ghp_" + "a" * 36)
    (tmp_path / "ok.txt").write_text("env: GITHUB_TOKEN\n")
    got = {(p, n) for p, n in scan_tree(tmp_path)}
    assert got == {
        ("a.txt", "pem_private_key"),
        ("b.txt", "aws_access_key"),
        ("c.txt", "github_pat"),
    }


def test_no_secret_patterns_in_repo_tree() -> None:
    assert scan_tree(ROOT) == []


def test_no_real_lab_hostnames_in_generic_committed_paths() -> None:
    assert lab_name_hits(ROOT) == []


def test_gitignore_covers_secret_files() -> None:
    lines = {l.strip() for l in (ROOT / ".gitignore").read_text().splitlines()}
    for needed in ("config/devenv.local.yaml", ".env", "**/*.pem", "**/kubeconfig"):
        assert needed in lines, needed


def test_env_example_has_no_values() -> None:
    for line in (ROOT / ".env.example").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, val = line.partition("=")
            assert val.strip() == "", f"{key} has a value in .env.example"
