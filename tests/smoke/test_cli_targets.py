"""TC-02: targets list from committed config (core API; CLI wraps this)."""

from __future__ import annotations

from pathlib import Path

from devenv.core.config import load_config
from devenv.core.envelope import validate_envelope
from devenv.core.targets import SEED_TARGET_IDS, targets_list_envelope

ROOT = Path(__file__).resolve().parents[2]


def test_targets_list_has_all_seed_ids_without_local_file(tmp_path: Path) -> None:
    env = targets_list_envelope(load_config(ROOT, local_path=tmp_path / "none.yaml"))
    validate_envelope(env)
    assert env["ok"] is True
    ids = {t["id"] for t in env["data"]["targets"]}
    assert SEED_TARGET_IDS <= ids
    assert len(SEED_TARGET_IDS) == 14
    for t in env["data"]["targets"]:
        assert t["preferred_host_types"]
