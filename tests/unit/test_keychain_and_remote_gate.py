"""OS keychain secret_refs and the network-caller gate on cvm / iacforge."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core import keychain
from devenv.core.config import Config, resolve_secret, secret_environ
from devenv.core.dispatch import Command, dispatch
from devenv.core.errors import DevenvError
from devenv.orchestrators.runner import FakeRunner, RunResult
from devenv.surfaces.mcp_server import handle_rpc

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
ENV = "DEVENV_REGISTRY_TOKEN"
ART = {"kind": "file", "name": "x", "version": "1", "digest": "sha256:" + "0" * 64}


def cfg(flag: bool = True) -> Config:
    return Config({"spec": {"secret_refs": {"registry_token": {"env": ENV, "keychain": flag}}}})


def store(value: str | None = "s3cret") -> FakeRunner:
    rc = 0 if value is not None else 1
    return FakeRunner(lambda argv: RunResult(rc, f"{value}\n" if value else "", ""))


@pytest.mark.parametrize("platform,head", [("linux", "secret-tool"), ("darwin", "security")])
def test_lookup_uses_the_platform_tool(platform, head) -> None:
    r = store()
    assert keychain.lookup("registry_token", runner=r, platform=platform) == "s3cret"
    assert r.calls[0][0] == head and "registry_token" in r.calls[0]


def test_lookup_unsupported_platform_or_missing_item() -> None:
    r = store()
    assert keychain.lookup("a", runner=r, platform="win32") is None and r.calls == []
    assert keychain.lookup("a", runner=store(None), platform="linux") is None


def test_environment_wins_over_keychain() -> None:
    r = store()
    assert resolve_secret(cfg(), "registry_token", {ENV: "from-env"}, runner=r) == "from-env"
    assert r.calls == []


def test_keychain_is_opt_in_per_ref() -> None:
    r = store()
    assert resolve_secret(cfg(), "registry_token", {}, runner=r, platform="linux") == "s3cret"
    with pytest.raises(DevenvError) as e:
        resolve_secret(cfg(False), "registry_token", {}, runner=r, platform="linux")
    assert e.value.code == "authz"


def test_secret_environ_adds_only_configured_names() -> None:
    r = store()
    env: dict[str, str] = {}
    assert secret_environ(cfg(), ENV, env, runner=r, platform="linux")[ENV] == "s3cret"
    assert env == {} and ENV not in secret_environ(cfg(False), ENV, env, runner=r, platform="linux")
    assert "OTHER" not in secret_environ(cfg(), "OTHER", env, runner=r, platform="linux")


def _publish(tmp_path, *, remote: bool, runner: FakeRunner) -> dict:
    src = tmp_path / "a.bin"
    src.write_bytes(b"x")
    args = {"path": str(src), "name": "a", "version": "1", "root": str(tmp_path / "reg"),
            "require_token": True, "_keychain_runner": runner}
    conf = cfg()
    return dispatch(Command("registry.publish", args), root=ROOT, config=conf, remote=remote)


def test_publish_reads_keychain_locally_but_never_for_network_callers(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.setattr(keychain.sys, "platform", "linux")
    r = store()
    assert _publish(tmp_path, remote=False, runner=r)["ok"]
    monkeypatch.setenv("DEVENV_LAB_ALLOW_WRITE", "1")
    r2 = store()
    assert _publish(tmp_path, remote=True, runner=r2)["error"]["code"] == "authz"
    assert r2.calls == []


def _deploy(tmp_path, orch: str, *, remote: bool, dry_run: bool = False) -> dict:
    stack = tmp_path / "stack.yaml"
    stack.write_text("apiVersion: iacforge/v1\n")
    config = {"task": "t"} if orch == "cvm" else {"stack": str(stack)}
    args = {"target_id": "t1", "artifact": ART, "orchestrator": orch, "config": config, "dry_run": dry_run,
            "_runner": FakeRunner(tools={orch}), "_platform": "linux"}
    return dispatch(Command("deploy", args), root=ROOT, local_path=FIXTURE, workdir=tmp_path, remote=remote)


@pytest.mark.parametrize("orch", ["cvm", "iacforge"])
def test_network_callers_need_the_opt_in(tmp_path, monkeypatch, orch) -> None:
    monkeypatch.delenv("DEVENV_LAB_ALLOW_SPEND", raising=False)
    monkeypatch.setenv("DEVENV_LAB_ALLOW_WRITE", "1")
    assert _deploy(tmp_path, orch, remote=True)["error"]["code"] == "authz"
    assert _deploy(tmp_path, orch, remote=True, dry_run=True)["ok"]
    handle = _deploy(tmp_path, orch, remote=False)["data"]["handle"]
    args = {"handle": handle, "_runner": FakeRunner(tools={orch}), "_platform": "linux"}
    denied = dispatch(Command("manage.destroy", args), root=ROOT, workdir=tmp_path, remote=True)
    assert denied["error"]["code"] == "authz"
    monkeypatch.setenv("DEVENV_LAB_ALLOW_SPEND", "1")
    assert _deploy(tmp_path, orch, remote=True)["ok"]


def test_mcp_tools_call_carries_the_remote_flag(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("DEVENV_LAB_ALLOW_SPEND", raising=False)
    monkeypatch.setattr("devenv.core.dispatch.shutil.which", lambda _t: None)
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "devenv_deploy", "arguments": {
        "target_id": "t1", "artifact": ART, "orchestrator": "cvm", "config": {"task": "t"}}}}
    env = handle_rpc(msg, root=ROOT, local_path=FIXTURE, remote=True)["result"]["structuredContent"]
    assert env["error"]["code"] in {"authz", "unsupported_platform"}
