"""Unit tests for mgtls trust facade (resolve / doctor / sign / verify)."""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

import pytest

from devenv.core.errors import DevenvError
from devenv.trust import SignatureRecord, doctor, resolve_mgtls, sign, verify

DIGEST = "sha256:" + ("a" * 64)


def test_resolve_mgtls_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    assert resolve_mgtls(which=lambda _: None) == str(bin_path.resolve())


def test_resolve_mgtls_from_env_checkout_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = tmp_path / "mgtls-src"
    (root / "bin").mkdir(parents=True)
    bin_path = root / "bin" / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(root))
    assert resolve_mgtls(which=lambda _: None) == str(bin_path.resolve())


def test_resolve_mgtls_from_path(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)
    assert resolve_mgtls(which=lambda t: "/usr/bin/mgtls" if t == "mgtls" else None) == "/usr/bin/mgtls"


def test_resolve_mgtls_missing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)
    assert resolve_mgtls(which=lambda _: None) is None


def test_doctor_reports_mgtls_and_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    rep = doctor(which=lambda _: None)
    assert rep.ok is True
    assert rep.mgtls_found is True
    assert rep.signing_identity_set is True
    d = rep.to_dict()
    assert d["ok"] is True and d["mgtls_found"] is True
    assert "test-signing-identity-placeholder" not in str(d)


def test_doctor_smoke_missing_mgtls(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)
    monkeypatch.delenv("DEVENV_SIGNING_IDENTITY", raising=False)
    rep = doctor(which=lambda _: None)
    assert rep.ok is False
    assert rep.mgtls_found is False
    assert any("mgtls" in w for w in rep.warnings)


def test_sign_verify_roundtrip_mgtls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    sig = sign(digest=DIGEST, scheme="mgtls", which=lambda _: None)
    assert isinstance(sig, SignatureRecord)
    assert sig.scheme == "mgtls"
    assert sig.digest == DIGEST
    assert len(sig.value) == 64  # hex sha256 hmac
    assert verify(digest=DIGEST, scheme="mgtls", value=sig.value, which=lambda _: None) is True
    assert "test-signing-identity-placeholder" not in str(sig.to_dict())


def test_sign_ad_hoc_without_mgtls(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    sig = sign(digest=DIGEST, scheme="ad_hoc", which=lambda _: None)
    assert sig.scheme == "ad_hoc"
    assert verify(digest=DIGEST, scheme="ad_hoc", value=sig.value, which=lambda _: None)


def test_sign_mgtls_missing_tool(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEVENV_MGTLS_ROOT", raising=False)
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    with pytest.raises(DevenvError) as ei:
        sign(digest=DIGEST, scheme="mgtls", which=lambda _: None)
    assert ei.value.code == "missing_tool"


def test_sign_missing_identity_authz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bin_path = tmp_path / "mgtls"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setenv("DEVENV_MGTLS_ROOT", str(bin_path))
    monkeypatch.delenv("DEVENV_SIGNING_IDENTITY", raising=False)
    with pytest.raises(DevenvError) as ei:
        sign(digest=DIGEST, scheme="mgtls", which=lambda _: None)
    assert ei.value.code == "authz"
    assert "DEVENV_SIGNING_IDENTITY" in ei.value.message


def test_sign_rejects_bad_digest(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    with pytest.raises(DevenvError) as ei:
        sign(digest="sha256:nothex", scheme="ad_hoc", which=lambda _: None)
    assert ei.value.code == "invalid_input"


def test_verify_mismatch(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    assert (
        verify(digest=DIGEST, scheme="ad_hoc", value="0" * 64, which=lambda _: None) is False
    )


def test_hmac_matches_stdlib(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEVENV_SIGNING_IDENTITY", "test-signing-identity-placeholder")
    sig = sign(digest=DIGEST, scheme="ad_hoc", which=lambda _: None)
    expected = hmac.new(
        b"test-signing-identity-placeholder",
        DIGEST.encode(),
        hashlib.sha256,
    ).hexdigest()
    assert sig.value == expected
