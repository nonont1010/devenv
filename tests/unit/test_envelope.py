"""TC-27: envelope helpers match contracts/envelope.schema.json."""

from __future__ import annotations

import pytest

from devenv.core.envelope import (
    ERROR_CODES,
    error_envelope,
    ok_envelope,
    validate_envelope,
)
from devenv.core.errors import DevenvError


def test_ok_envelope_is_schema_valid() -> None:
    env = ok_envelope("hosts list", {"hosts": []}, host="local")
    validate_envelope(env)
    assert env["ok"] is True
    assert env["exit_code"] == 0
    assert env["command"] == "hosts list"
    assert "error" not in env
    assert env["started_at"].endswith("Z")


def test_error_envelope_on_failure_is_schema_valid() -> None:
    err = DevenvError("unknown_host", "no such host", path="hosts[0]")
    env = error_envelope("hosts probe", err, host="local", warnings=["w"])
    validate_envelope(env)
    assert env["ok"] is False
    assert 0 < env["exit_code"] <= 255
    assert env["error"] == {
        "code": "unknown_host",
        "message": "no such host",
        "path": "hosts[0]",
        "retryable": False,
    }
    assert env["warnings"] == ["w"]


@pytest.mark.parametrize("code", sorted(ERROR_CODES))
def test_every_error_code_yields_valid_envelope(code: str) -> None:
    validate_envelope(error_envelope("x", DevenvError(code, "m")))


def test_unknown_error_code_rejected() -> None:
    with pytest.raises(ValueError):
        DevenvError("not_a_code", "m")


def test_validate_envelope_rejects_missing_fields() -> None:
    with pytest.raises(DevenvError) as ei:
        validate_envelope({"ok": True})
    assert ei.value.code == "invalid_input"


def test_validate_envelope_rejects_extra_fields() -> None:
    env = ok_envelope("x")
    env["surprise"] = 1
    with pytest.raises(DevenvError):
        validate_envelope(env)
