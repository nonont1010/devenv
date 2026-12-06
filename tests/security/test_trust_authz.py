"""Trust sign/verify: identity from env only; never accept literal secrets."""

from pathlib import Path

import pytest

from devenv.core.errors import DevenvError
from devenv.trust import sign, verify

DIGEST = "sha256:" + ("c" * 64)


def test_sign_missing_identity(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_SIGNING_IDENTITY", raising=False)
    with pytest.raises(DevenvError) as ei:
        sign(digest=DIGEST, scheme="ad_hoc", which=lambda _: None)
    assert ei.value.code == "authz"
    assert "DEVENV_SIGNING_IDENTITY" in ei.value.message


def test_verify_missing_identity(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_SIGNING_IDENTITY", raising=False)
    with pytest.raises(DevenvError) as ei:
        verify(digest=DIGEST, scheme="ad_hoc", value="0" * 64, which=lambda _: None)
    assert ei.value.code == "authz"


def test_sign_value_never_embeds_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    secret = "super-secret-signing-material-do-not-leak"
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", secret)
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    sig = sign(digest=DIGEST, scheme="mgtls", which=lambda _: None)
    blob = str(sig.to_dict())
    assert secret not in blob
    assert secret not in sig.value
