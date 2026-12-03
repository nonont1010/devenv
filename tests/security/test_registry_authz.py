"""TC-SEC-03: registry publish/pull require token env when gated."""

from pathlib import Path

import pytest

from devenv.core.errors import DevenvError
from devenv.registry import publish, pull


def test_require_token_missing_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_REGISTRY_TOKEN", raising=False)
    src = tmp_path / "f.bin"
    src.write_text("x")
    with pytest.raises(DevenvError) as ei:
        publish(
            src=src,
            name="pkg",
            version="1.0.0",
            root=tmp_path / "reg",
            require_token=True,
        )
    assert ei.value.code == "authz"
    assert "DEVENV_REGISTRY_TOKEN" in ei.value.message
    assert "x" not in ei.value.message  # never leak payload / token material via this path


def test_require_token_empty_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEVENV_REGISTRY_TOKEN", "")
    src = tmp_path / "f.bin"
    src.write_text("x")
    with pytest.raises(DevenvError) as ei:
        pull(
            name="pkg",
            dest=tmp_path / "out",
            root=tmp_path / "reg",
            require_token=True,
        )
    assert ei.value.code == "authz"


def test_require_token_with_env_publish_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEVENV_REGISTRY_TOKEN", "test-token-placeholder")
    src = tmp_path / "f.bin"
    src.write_bytes(b"authz-ok")
    root = tmp_path / "reg"
    rec = publish(
        src=src,
        name="pkg",
        version="1.0.0",
        root=root,
        require_token=True,
    )
    dest = tmp_path / "out.bin"
    pulled = pull(
        name="pkg",
        dest=dest,
        version="1.0.0",
        root=root,
        require_token=True,
    )
    assert dest.read_bytes() == b"authz-ok"
    assert pulled.digest == rec.digest
    assert "test-token-placeholder" not in rec.to_dict().get("uri", "")
