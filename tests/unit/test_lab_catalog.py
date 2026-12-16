"""Unit tests for lab discovery catalog (ADR 0003)."""

from __future__ import annotations

import json

import pytest

from devenv.core.errors import DevenvError
from devenv.discovery import CatalogEntry, CatalogSnapshot, default_catalog, get_entry, list_entries


REQUIRED_IDS = (
    "devenv.mcp.stdio",
    "devenv.http.local",
    "devenv.registry",
    "devenv.trust",
    "devenv.pipeline",
    "devenv.mcp.lan",
)


def test_default_catalog_shape() -> None:
    snap = default_catalog()
    assert isinstance(snap, CatalogSnapshot)
    assert snap.api_version == "devenv.lab_catalog/v1"
    assert snap.generated_at.endswith("Z")
    assert snap.notes
    ids = [e.id for e in snap.entries]
    for required in REQUIRED_IDS:
        assert required in ids
    assert ids.count("devenv.mcp.lan") == 1


def test_entry_statuses_and_kinds() -> None:
    by_id = {e.id: e for e in default_catalog().entries}
    assert by_id["devenv.mcp.stdio"].status == "available"
    assert by_id["devenv.mcp.stdio"].kind == "mcp_stdio"
    assert "python -m devenv.surfaces.mcp_server" in by_id["devenv.mcp.stdio"].how_to_connect["command"]
    assert by_id["devenv.http.local"].status == "available"
    assert by_id["devenv.http.local"].kind == "http_api"
    assert by_id["devenv.registry"].tools == ["devenv_registry_publish", "devenv_registry_pull"]
    assert by_id["devenv.trust"].status == "available"
    assert by_id["devenv.pipeline"].status == "available"
    lan = by_id["devenv.mcp.lan"]
    assert lan.status == "available"
    assert lan.how_to_connect["transport"] == "lan_mcp"
    assert lan.how_to_connect["command"] == "devenv-lan"
    assert "ADR 0003" in lan.summary or "ADR 0003" in str(lan.how_to_connect)


def test_no_secrets_in_catalog_payload() -> None:
    blob = json.dumps(default_catalog().to_dict())
    # Env names are fine; literal secret-looking values must not appear.
    assert "hunter2" not in blob
    assert "BEGIN PRIVATE" not in blob
    assert "DEVENV_LAB_TOKEN=" not in blob
    assert "DEVENV_REGISTRY_TOKEN" in blob  # name only, via how_to_connect


def test_base_url_stripped_and_applied() -> None:
    snap = default_catalog(base_url="http://LAB_HOST:8790/")
    http = next(e for e in snap.entries if e.id == "devenv.http.local")
    assert http.how_to_connect["base_url"] == "http://LAB_HOST:8790"
    lan = next(e for e in snap.entries if e.id == "devenv.mcp.lan")
    assert lan.how_to_connect["catalog_http"]["base_url"] == "http://LAB_HOST:8790"
    assert lan.how_to_connect["base_url"] == "http://LAB_HOST:8791"
    assert lan.how_to_connect["command_url"] == "http://LAB_HOST:8791/api/command"
    assert http.how_to_connect["health_url"].startswith("http://LAB_HOST:8790/")


def test_list_and_get() -> None:
    snap = default_catalog()
    all_entries = list_entries(catalog=snap)
    assert len(all_entries) == len(snap.entries)
    available = list_entries(catalog=snap, status="available")
    assert all(e.status == "available" for e in available)
    assert get_entry("devenv.mcp.stdio", catalog=snap).id == "devenv.mcp.stdio"


def test_get_unknown_and_invalid() -> None:
    with pytest.raises(DevenvError) as ei:
        get_entry("nope.missing")
    assert ei.value.code == "invalid_input"
    with pytest.raises(DevenvError) as ei2:
        get_entry("")
    assert ei2.value.code == "invalid_input"


def test_to_dict_roundtrip_keys() -> None:
    entry = CatalogEntry(
        id="x",
        kind="cli",
        title="t",
        summary="s",
        status="available",
        how_to_connect={"a": 1},
        tools=["t1"],
        tags=["tag"],
    )
    d = entry.to_dict()
    assert set(d) == {
        "id",
        "kind",
        "title",
        "summary",
        "status",
        "how_to_connect",
        "tools",
        "tags",
    }
