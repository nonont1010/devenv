import hashlib
import json

import pytest

from devenv.orchestrators import ArtifactRef, ConfigError, DeployRequest, DigestMismatchError
from devenv.orchestrators.local_fs import LocalFsDriver, sha256_path
from devenv.orchestrators.runner import FakeRunner


def art(p, kind="file", digest=None):
    return ArtifactRef(kind, p.name, "1", digest or "sha256:" + sha256_path(p), uri=p.as_uri())


@pytest.fixture
def drv():
    return LocalFsDriver(runner=FakeRunner(tools=set()))


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "src" / "app.bin"
    p.parent.mkdir()
    p.write_bytes(b"payload-bytes")
    return p


def req(src, tmp_path, **kw):
    cfg = kw.pop("config", {})
    return DeployRequest("t1", "h1", kw.pop("artifact", art(src)), cfg, tmp_path / "wd", **kw)


def test_sha256_matches_hashlib(src):
    assert sha256_path(src) == hashlib.sha256(b"payload-bytes").hexdigest()


def test_deploy_copies_file(drv, src, tmp_path):
    r = drv.deploy(req(src, tmp_path))
    out = tmp_path / "wd" / "local_fs" / "t1" / "payload" / "app.bin"
    assert out.read_bytes() == b"payload-bytes"
    assert r.endpoints["path"] == str(out.resolve())
    st = drv.status(r.handle)
    assert st.phase == "running" and st.healthy


def test_custom_nested_dest(drv, src, tmp_path):
    r = drv.deploy(req(src, tmp_path, config={"dest": "bin/x/app"}))
    assert (tmp_path / "wd/local_fs/t1/payload/bin/x/app").read_bytes() == b"payload-bytes"
    assert drv.status(r.handle).healthy


def test_directory_artifact(drv, tmp_path):
    d = tmp_path / "d"
    (d / "s").mkdir(parents=True)
    (d / "a").write_text("1")
    (d / "s" / "b").write_text("2")
    r = drv.deploy(DeployRequest("t1", "h1", art(d, "directory"), {}, tmp_path / "wd"))
    assert (tmp_path / "wd/local_fs/t1/payload/d/s/b").read_text() == "2"
    assert drv.status(r.handle).healthy


def test_digest_mismatch(drv, src, tmp_path):
    bad = art(src, digest="sha256:" + "0" * 64)
    with pytest.raises(DigestMismatchError):
        drv.deploy(req(src, tmp_path, artifact=bad))
    assert not (tmp_path / "wd").exists()


def test_dry_run_writes_nothing(drv, src, tmp_path):
    r = drv.deploy(req(src, tmp_path, dry_run=True))
    assert r.warnings and "dry-run" in r.warnings[0]
    assert not (tmp_path / "wd").exists()


def test_unsupported_kind_and_uri(drv, src, tmp_path):
    with pytest.raises(ConfigError):
        drv.deploy(req(src, tmp_path, artifact=ArtifactRef("oci_image", "x", "1", "sha256:" + "0" * 64, uri="oci://x")))
    with pytest.raises(ConfigError):
        drv.deploy(req(src, tmp_path, artifact=ArtifactRef("file", "x", "1", "sha256:" + "0" * 64)))
    with pytest.raises(ConfigError):
        drv.deploy(req(src, tmp_path, artifact=ArtifactRef("file", "x", "1", "sha256:" + "0" * 64, uri="https://e/x")))


def test_redeploy_new_content_replaces(drv, src, tmp_path):
    h1 = drv.deploy(req(src, tmp_path)).handle
    src.write_bytes(b"v2")
    h2 = drv.deploy(req(src, tmp_path)).handle
    assert (tmp_path / "wd/local_fs/t1/payload/app.bin").read_bytes() == b"v2"
    assert h2.created_at == h1.created_at and h2.id == h1.id
    assert not list((tmp_path / "wd/local_fs/t1").glob(".stage-*"))


def test_drift_detected_and_repaired(drv, src, tmp_path):
    h = drv.deploy(req(src, tmp_path)).handle
    (tmp_path / "wd/local_fs/t1/payload/app.bin").write_text("tampered")
    assert drv.status(h).phase == "degraded"
    drv.deploy(req(src, tmp_path))
    assert drv.status(h).phase == "running"


def test_logs_and_exec(src, tmp_path):
    fr = FakeRunner(tools=set())
    drv = LocalFsDriver(runner=fr)
    h = drv.deploy(req(src, tmp_path)).handle
    assert "deployed" in drv.logs(h)
    assert drv.logs(h, tail=0) == ""
    res = drv.exec(h, ["ls"])
    assert res.exit_code == 0 and fr.calls == [["ls"]]
    with pytest.raises(ConfigError):
        drv.exec(h, [])


def test_status_not_deployed(drv, tmp_path):
    from devenv.orchestrators import DeploymentHandle
    h = DeploymentHandle("local_fs", "t1", "h1", str(tmp_path / "wd/local_fs/t1"), "2026-01-01T00:00:00Z")
    st = drv.status(h)
    assert st.phase == "stopped" and not st.healthy


def test_state_marker_written(drv, src, tmp_path):
    drv.deploy(req(src, tmp_path))
    st = json.loads((tmp_path / "wd/local_fs/t1/state.json").read_text())
    assert st["driver"] == "local_fs" and st["artifact_digest"].startswith("sha256:")
