"""Contract: lab catalog via dispatch, MCP, CLI, and HTTP."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.surfaces.cli import app
from devenv.surfaces.mcp_server import TOOL_NAMES, call_tool

ROOT = Path(__file__).resolve().parents[2]


def _strip_generated(data: dict) -> dict:
    out = copy.deepcopy(data)
    out.pop("generated_at", None)
    return out


def test_dispatch_lab_catalog() -> None:
    env = dispatch(Command("lab.catalog", {}), root=ROOT)
    validate_envelope(env)
    assert env["ok"] is True
    assert env["command"] == "lab catalog"
    data = env["data"]
    assert data["api_version"] == "devenv.lab_catalog/v1"
    ids = {e["id"] for e in data["entries"]}
    assert "devenv.mcp.stdio" in ids
    assert "devenv.mcp.lan" in ids


def test_dispatch_lab_catalog_get() -> None:
    env = dispatch(Command("lab.catalog_get", {"entry_id": "devenv.registry"}), root=ROOT)
    validate_envelope(env)
    assert env["ok"] is True
    assert env["data"]["id"] == "devenv.registry"
    bad = dispatch(Command("lab.catalog_get", {"entry_id": "nope"}), root=ROOT)
    validate_envelope(bad)
    assert bad["ok"] is False
    assert bad["error"]["code"] == "invalid_input"


def test_mcp_tools_registered() -> None:
    assert "devenv_lab_catalog" in TOOL_NAMES
    assert "devenv_lab_catalog_get" in TOOL_NAMES
    env = call_tool("devenv_lab_catalog", {}, root=ROOT)
    validate_envelope(env)
    assert env["ok"] is True
    got = call_tool("devenv_lab_catalog_get", {"entry_id": "devenv.trust"}, root=ROOT)
    assert got["ok"] is True
    assert got["data"]["id"] == "devenv.trust"


def test_cli_lab_catalog() -> None:
    r = CliRunner().invoke(app, ["--json", "lab", "catalog"])
    env = json.loads(r.stdout)
    assert r.exit_code == 0
    validate_envelope(env)
    assert env["ok"] is True
    r2 = CliRunner().invoke(app, ["--json", "lab", "catalog-get", "devenv.pipeline"])
    env2 = json.loads(r2.stdout)
    assert r2.exit_code == 0
    assert env2["data"]["id"] == "devenv.pipeline"


def test_surface_data_alignment() -> None:
    core = dispatch(Command("lab.catalog", {"base_url": "http://LAB_HOST:8790"}), root=ROOT)
    mcp = call_tool(
        "devenv_lab_catalog",
        {"base_url": "http://LAB_HOST:8790"},
        root=ROOT,
    )
    cli = json.loads(
        CliRunner()
        .invoke(app, ["--json", "lab", "catalog", "--base-url", "http://LAB_HOST:8790"])
        .stdout
    )
    for env in (core, mcp, cli):
        validate_envelope(env)
        assert env["ok"] is True
    assert _strip_generated(core["data"]) == _strip_generated(mcp["data"])
    assert _strip_generated(core["data"]) == _strip_generated(cli["data"])


def test_http_catalog_routes() -> None:
    pytest.importorskip("starlette")
    pytest.importorskip("httpx")
    from starlette.testclient import TestClient

    from devenv.surfaces.lab_catalog_http import create_app

    client = TestClient(create_app(bind_host="127.0.0.1"))
    assert client.get("/lab/health").json() == {"ok": True}
    cat = client.get("/lab/catalog").json()
    assert cat["api_version"] == "devenv.lab_catalog/v1"
    assert any(e["id"] == "devenv.mcp.stdio" for e in cat["entries"])
    one = client.get("/lab/catalog/devenv.mcp.stdio")
    assert one.status_code == 200
    assert one.json()["id"] == "devenv.mcp.stdio"
    missing = client.get("/lab/catalog/nope.missing")
    assert missing.status_code == 404
    body = missing.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_input"
