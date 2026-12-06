"""Trust surface: dispatch doctor/sign/verify, MCP tool names, authz."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.dispatch import COMMANDS, Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.surfaces.mcp_server import TOOL_NAMES, list_tools

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"
DIGEST = "sha256:" + ("b" * 64)


def _dispatch(name: str, args: dict | None = None):
    return dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE)


def test_mcp_trust_tool_names_present() -> None:
    names = {t["name"] for t in list_tools()}
    assert "devenv_trust_doctor" in names
    assert "devenv_trust_sign" in names
    assert "devenv_trust_verify" in names
    assert "devenv_trust_doctor" in TOOL_NAMES
    assert "trust.doctor" in COMMANDS
    assert "trust.sign" in COMMANDS
    assert "trust.verify" in COMMANDS


def test_dispatch_rejects_literal_signing_identity() -> None:
    env = _dispatch(
        "trust.sign",
        {"digest": DIGEST, "scheme": "ad_hoc", "signing_identity": "literal-secret"},
    )
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "authz"
    assert "literal-secret" not in str(env)


def test_dispatch_trust_doctor_and_sign_verify(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")

    doc = _dispatch("trust.doctor")
    validate_envelope(doc)
    assert doc["ok"] is True, doc
    assert doc["command"] == "trust doctor"
    assert doc["data"]["mgtls_found"] is True
    assert doc["data"]["ok"] is True

    signed = _dispatch("trust.sign", {"digest": DIGEST, "scheme": "mgtls"})
    validate_envelope(signed)
    assert signed["ok"] is True, signed
    assert signed["data"]["scheme"] == "mgtls"
    assert signed["data"]["digest"] == DIGEST
    value = signed["data"]["value"]

    verified = _dispatch(
        "trust.verify",
        {"digest": DIGEST, "scheme": "mgtls", "value": value},
    )
    validate_envelope(verified)
    assert verified["ok"] is True, verified
    assert verified["data"]["valid"] is True


def test_aggregate_doctor_includes_trust(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)

    def which(tool: str) -> str | None:
        # Host tools present; mgtls deliberately absent for soft-warn path.
        if tool == "mgtls":
            return None
        return f"/bin/{tool}"

    env = _dispatch("doctor", {"_which": which})
    validate_envelope(env)
    assert env["ok"] is True  # host tools present; trust soft-warns
    trust = (env.get("data") or {}).get("trust")
    assert isinstance(trust, dict)
    assert trust.get("mgtls_found") is False
    assert any("mgtls" in w for w in (env.get("warnings") or []))
