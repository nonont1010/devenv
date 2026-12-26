"""devenv.core.dispatch: single command path returning schema-valid envelopes."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.core.targets import SEED_TARGET_IDS
from devenv.orchestrators.local_fs import sha256_path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def run(name, args=None, **kw):
    env = dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE, **kw)
    validate_envelope(env)
    return env


def test_hosts_list() -> None:
    env = run("hosts.list")
    assert env["ok"] and env["command"] == "hosts list"
    assert len(env["data"]["hosts"]) == 4
    assert len({h["host_type"] for h in env["data"]["hosts"]}) == 4


def test_targets_list_has_seeds() -> None:
    env = run("targets.list")
    assert env["ok"]
    assert SEED_TARGET_IDS <= {t["id"] for t in env["data"]["targets"]}


def test_targets_show_known_and_unknown() -> None:
    env = run("targets.show", {"target_id": "local.fs"})
    assert env["ok"] and env["command"] == "targets show"
    assert env["data"]["target"]["id"] == "local.fs"
    bad = run("targets.show", {"target_id": "nope"})
    assert not bad["ok"] and bad["error"]["code"] == "unknown_target"
    assert run("targets.show")["error"]["code"] == "invalid_input"


def test_hosts_probe_and_doctor() -> None:
    none = lambda t: None  # noqa: E731
    env = run("hosts.probe", {"all": True, "_which": none})
    assert env["ok"] and len(env["data"]["reports"]) == 4
    one = run("hosts.probe", {"host_id": "linux-farm-01", "_which": none})
    assert one["host"] == "linux-farm-01" and len(one["data"]["reports"]) == 1
    assert run("hosts.probe")["error"]["code"] == "invalid_input"
    assert run("hosts.probe", {"host_id": "zzz"})["error"]["code"] == "unknown_host"
    d = run("hosts.doctor", {"host_id": "linux-farm-01", "_which": none})
    assert d["ok"] and d["data"]["host"] == "linux-farm-01" and not d["data"]["ok"]


def test_doctor_aggregate() -> None:
    env = run("doctor", {"_which": lambda t: f"/bin/{t}"})
    assert env["ok"] and env["data"]["ok"] is True and len(env["data"]["hosts"]) == 4
    env = run("doctor", {"_which": lambda t: None})
    assert env["data"]["ok"] is False


def test_orchestrators_list() -> None:
    env = run("orchestrators.list")
    by = {o["name"]: o for o in env["data"]["orchestrators"]}
    assert {"local_fs", "docker"} <= set(by)
    assert set(by["local_fs"]) == {"name", "maturity", "platforms", "target_kinds"}
    assert by["local_fs"]["target_kinds"] == ["filesystem"]


def test_guests_list() -> None:
    env = run("guests.list")
    by = {g["name"]: g for g in env["data"]["guests"]}
    assert "linux_libvirt" in by
    assert set(by["linux_libvirt"]) == {"name", "os", "arches", "host_backends", "maturity"}


def test_unknown_command() -> None:
    env = dispatch(Command("nope.nothing"), root=ROOT, local_path=FIXTURE)
    validate_envelope(env)
    assert env["ok"] is False and env["error"]["code"] == "invalid_input"


@pytest.mark.parametrize("key", ["token", "password"])
def test_literal_secret_rejected(key) -> None:
    env = run("hosts.list", {key: "hunter2"})
    assert env["ok"] is False and env["error"]["code"] in {"authz", "invalid_input"}
    assert "hunter2" not in str(env)
    assert run("hosts.list", {"token_env": "MY_TOKEN"})["ok"]


def test_bad_config_never_raises(tmp_path) -> None:
    env = dispatch(Command("hosts.list"), root=tmp_path / "missing")
    validate_envelope(env)
    assert env["ok"] is False


def test_deploy_status_destroy_roundtrip(tmp_path) -> None:
    src = tmp_path / "app.bin"
    src.write_bytes(b"payload")
    art = {"kind": "file", "name": "app.bin", "version": "1",
           "digest": "sha256:" + sha256_path(src), "uri": src.as_uri()}
    wd = tmp_path / "wd"
    args = {"target_id": "local.fs", "artifact": art}

    dry = run("deploy", {**args, "dry_run": True}, workdir=wd)
    assert dry["ok"] and dry["data"]["dry_run"] is True
    assert not (wd / "local_fs" / "local.fs" / "state.json").exists()

    env = run("deploy", args, workdir=wd)
    assert env["ok"] and env["command"] == "deploy"
    handle = env["data"]["handle"]
    assert handle["orchestrator"] == "local_fs"
    assert Path(env["data"]["endpoints"]["path"]).read_bytes() == b"payload"

    st = run("manage.status", {"handle": handle})
    assert st["ok"] and st["data"]["phase"] == "running" and st["data"]["healthy"]

    for _ in range(2):  # idempotent
        d = run("manage.destroy", {"handle": handle})
        assert d["ok"] and d["data"]["destroyed"] is True
    assert run("manage.status", {"handle": handle})["data"]["phase"] == "stopped"


def test_deploy_errors(tmp_path) -> None:
    art = {"kind": "file", "name": "x", "version": "1", "digest": "sha256:" + "0" * 64,
           "uri": (tmp_path / "missing").as_uri()}
    base = {"target_id": "local.fs", "artifact": art}
    assert run("deploy", base, workdir=tmp_path)["error"]["code"] == "invalid_input"
    assert run("deploy", {**base, "orchestrator": "zzz"}, workdir=tmp_path)["error"]["code"] == "unknown_orchestrator"
    assert run("deploy", {"target_id": "t"}, workdir=tmp_path)["error"]["code"] == "invalid_input"
    assert run("manage.status", {"handle": {}})["error"]["code"] == "invalid_input"


def test_default_workdir_is_stable_for_local_fs(tmp_path) -> None:
    src = tmp_path / "a.txt"
    src.write_text("a")
    art = {"kind": "file", "name": "a.txt", "version": "1", "digest": "sha256:" + sha256_path(src),
           "uri": src.as_uri()}
    args = {"target_id": "stable.fs", "artifact": art, "dry_run": True}
    ids = {run("deploy", args)["data"]["handle"]["id"] for _ in range(2)}
    assert ids == {str(ROOT / "target" / "devenv" / "local_fs" / "stable.fs")}
