"""Config merge: devenv.yaml <- devenv.local.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.config import load_config
from devenv.core.errors import DevenvError

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def _repo(tmp_path: Path, base: str, local: str | None = None) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "devenv.yaml").write_text(base)
    if local is not None:
        (tmp_path / "config" / "devenv.local.yaml").write_text(local)
    return tmp_path


def test_committed_config_loads_without_local() -> None:
    cfg = load_config(ROOT, local_path=ROOT / "no-such-local.yaml")
    assert cfg.has_local is False
    assert "apple_silicon_workstation" in cfg.spec["host_types"]
    assert any("devenv.local.yaml" in w or "local" in w for w in cfg.warnings)


def test_overlay_adds_hosts_and_keeps_base() -> None:
    cfg = load_config(ROOT, local_path=FIXTURE)
    assert cfg.has_local is True
    assert len(cfg.spec["hosts"]) == 4
    assert "targets" in cfg.spec and "capacity" in cfg.spec
    assert cfg.warnings == []


def test_default_local_path_is_config_devenv_local_yaml(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  a: 1\n", "spec:\n  b: 2\n")
    cfg = load_config(repo)
    assert cfg.spec == {"a": 1, "b": 2}
    assert cfg.has_local


def test_dicts_deep_merge_scalars_override(tmp_path: Path) -> None:
    repo = _repo(
        tmp_path,
        "spec:\n  x: {a: 1, b: 2}\n  y: base\n",
        "spec:\n  x: {b: 3, c: 4}\n  y: local\n",
    )
    assert load_config(repo).spec == {"x": {"a": 1, "b": 3, "c": 4}, "y": "local"}


def test_lists_of_id_dicts_merge_by_id(tmp_path: Path) -> None:
    repo = _repo(
        tmp_path,
        "spec:\n  targets:\n    - {id: a, v: 1}\n    - {id: b, v: 1}\n",
        "spec:\n  targets:\n    - {id: b, v: 2}\n    - {id: c, v: 3}\n",
    )
    got = load_config(repo).spec["targets"]
    assert got == [{"id": "a", "v": 1}, {"id": "b", "v": 2}, {"id": "c", "v": 3}]


def test_plain_lists_replace(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  l: [1, 2]\n", "spec:\n  l: [9]\n")
    assert load_config(repo).spec["l"] == [9]


def test_missing_base_config(tmp_path: Path) -> None:
    with pytest.raises(DevenvError) as ei:
        load_config(tmp_path)
    assert ei.value.code == "invalid_input"


def test_malformed_yaml(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec: [unclosed\n")
    with pytest.raises(DevenvError) as ei:
        load_config(repo)
    assert ei.value.code == "invalid_input"


def test_non_mapping_root(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "- just\n- a list\n")
    with pytest.raises(DevenvError):
        load_config(repo)


def test_inputs_not_mutated_between_loads() -> None:
    a = load_config(ROOT, local_path=FIXTURE)
    a.data["spec"]["hosts"].clear()
    b = load_config(ROOT, local_path=FIXTURE)
    assert len(b.spec["hosts"]) == 4
