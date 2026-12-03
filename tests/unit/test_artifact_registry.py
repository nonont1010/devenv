"""Unit tests for local FS artifact registry publish/pull."""

import hashlib
import re
from pathlib import Path

import pytest

from devenv.core.errors import DevenvError
from devenv.registry import ArtifactRecord, default_root, publish, pull

DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")


def _src(tmp_path: Path, text: str = "hello-artifact\n") -> Path:
    p = tmp_path / "payload.bin"
    p.write_text(text)
    return p


def test_publish_creates_blob_and_ref(tmp_path: Path):
    root = tmp_path / "registry"
    src = _src(tmp_path)
    rec = publish(src=src, name="demo/app", version="1.0.0", root=root)
    assert isinstance(rec, ArtifactRecord)
    assert DIGEST_RE.match(rec.digest)
    hex_part = rec.digest.split(":", 1)[1]
    blob = root / "blobs" / "sha256" / hex_part
    ref = root / "refs" / "demo" / "app" / "1.0.0.json"
    assert blob.is_file()
    assert blob.read_bytes() == src.read_bytes()
    assert ref.is_file()
    assert rec.uri == blob.resolve().as_uri()
    d = rec.to_dict()
    assert set(d) >= {"kind", "name", "version", "digest"}
    assert d["kind"] == "file" and d["name"] == "demo/app" and d["version"] == "1.0.0"


def test_pull_restores_identical_bytes(tmp_path: Path):
    root = tmp_path / "registry"
    src = _src(tmp_path, "roundtrip-bytes\n")
    published = publish(src=src, name="pkg", version="0.1.0", root=root)
    dest = tmp_path / "out" / "pkg.bin"
    pulled = pull(name="pkg", dest=dest, version="0.1.0", root=root)
    assert dest.read_bytes() == src.read_bytes()
    assert pulled.digest == published.digest
    assert DIGEST_RE.match(pulled.digest)
    expected = "sha256:" + hashlib.sha256(src.read_bytes()).hexdigest()
    assert pulled.digest == expected


def test_path_traversal_name_rejected(tmp_path: Path):
    root = tmp_path / "registry"
    src = _src(tmp_path)
    with pytest.raises(DevenvError) as ei:
        publish(src=src, name="../evil", version="1.0.0", root=root)
    assert ei.value.code == "invalid_input"
    assert not (tmp_path / "evil").exists()


def test_digest_mismatch_on_pull(tmp_path: Path):
    root = tmp_path / "registry"
    src = _src(tmp_path)
    publish(src=src, name="pkg", version="1.0.0", root=root)
    bad = "sha256:" + ("0" * 64)
    with pytest.raises(DevenvError) as ei:
        pull(name="pkg", dest=tmp_path / "out.bin", version="1.0.0", digest=bad, root=root)
    assert ei.value.code == "invalid_input"
    assert "digest mismatch" in ei.value.message


def test_default_root():
    assert default_root(Path("/repo")) == Path("/repo/target/devenv/registry")


def test_idempotent_same_digest(tmp_path: Path):
    root = tmp_path / "registry"
    src = _src(tmp_path)
    a = publish(src=src, name="pkg", version="1.0.0", root=root)
    b = publish(src=src, name="pkg", version="1.0.0", root=root)
    assert a.digest == b.digest


def test_conflict_different_digest(tmp_path: Path):
    root = tmp_path / "registry"
    publish(src=_src(tmp_path, "a"), name="pkg", version="1.0.0", root=root)
    other = tmp_path / "other.bin"
    other.write_text("b")
    with pytest.raises(DevenvError) as ei:
        publish(src=other, name="pkg", version="1.0.0", root=root)
    assert ei.value.code == "invalid_input"
