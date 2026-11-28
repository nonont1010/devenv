"""TC-01: hosts list (core API; CLI wraps this) with fixture inventory."""

from __future__ import annotations

from pathlib import Path

from devenv.core.config import load_config
from devenv.core.envelope import validate_envelope
from devenv.core.hosts import hosts_list_envelope

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def test_hosts_list_envelope_ok_with_four_types() -> None:
    env = hosts_list_envelope(load_config(ROOT, local_path=FIXTURE))
    validate_envelope(env)
    assert env["ok"] is True
    assert env["command"] == "hosts list"
    types = {h["host_type"] for h in env["data"]["hosts"]}
    assert len(types) == 4
    assert {h["id"] for h in env["data"]["hosts"]} >= {"apple-ws-01", "linux-farm-01"}


def test_hosts_list_without_local_is_ok_but_warns(tmp_path: Path) -> None:
    env = hosts_list_envelope(load_config(ROOT, local_path=tmp_path / "none.yaml"))
    validate_envelope(env)
    assert env["ok"] is True and env["data"]["hosts"] == []
    assert env["warnings"]
