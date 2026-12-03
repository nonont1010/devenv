"""Registry surface: dispatch publish/pull roundtrip, MCP tool names, authz."""

from __future__ import annotations

from pathlib import Path

from devenv.core.dispatch import COMMANDS, Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.surfaces.mcp_server import TOOL_NAMES, list_tools

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def test_mcp_registry_tool_names_present() -> None:
    names = {t["name"] for t in list_tools()}
    assert "devenv_registry_publish" in names
    assert "devenv_registry_pull" in names
    assert "devenv_registry_publish" in TOOL_NAMES
    assert "devenv_registry_pull" in TOOL_NAMES
    assert "registry.publish" in COMMANDS
    assert "registry.pull" in COMMANDS


def test_dispatch_rejects_literal_token() -> None:
    env = dispatch(
        Command(
            "registry.publish",
            {
                "path": "/tmp/x",
                "name": "n",
                "version": "1",
                "token": "s3cr3t-value",
            },
        ),
    )
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "authz"
    assert "s3cr3t-value" not in str(env)


def test_dispatch_publish_pull_roundtrip(tmp_path: Path) -> None:
    src = tmp_path / "payload.bin"
    src.write_bytes(b"devenv-registry-roundtrip-payload")
    reg_root = tmp_path / "registry"
    dest = tmp_path / "out.bin"

    pub = dispatch(
        Command(
            "registry.publish",
            {
                "path": str(src),
                "name": "demo/pkg",
                "version": "0.1.0",
                "root": str(reg_root),
            },
        ),
        root=ROOT,
        local_path=FIXTURE,
    )
    validate_envelope(pub)
    assert pub["ok"] is True, pub
    assert pub["command"] == "registry publish"
    data = pub["data"]
    assert data["name"] == "demo/pkg"
    assert data["version"] == "0.1.0"
    assert data["digest"].startswith("sha256:")
    assert len(data["digest"]) == len("sha256:") + 64

    pulled = dispatch(
        Command(
            "registry.pull",
            {
                "name": "demo/pkg",
                "dest": str(dest),
                "version": "0.1.0",
                "root": str(reg_root),
            },
        ),
        root=ROOT,
        local_path=FIXTURE,
    )
    validate_envelope(pulled)
    assert pulled["ok"] is True, pulled
    assert pulled["command"] == "registry pull"
    assert pulled["data"]["digest"] == data["digest"]
    assert dest.read_bytes() == src.read_bytes()
