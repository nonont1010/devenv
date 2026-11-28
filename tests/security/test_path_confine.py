"""local_fs jail: traversal, absolute paths, symlinks, forged handles."""

import os
from pathlib import Path

import pytest

from devenv.orchestrators import (
    ArtifactRef, ConfigError, DeployRequest, DeploymentHandle, PathConfinementError,
)
from devenv.orchestrators.local_fs import LocalFsDriver, sha256_path
from devenv.orchestrators.runner import FakeRunner


@pytest.fixture
def drv():
    return LocalFsDriver(runner=FakeRunner(tools=set()))


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "s.txt"
    p.write_text("data")
    return p


def req(src, wd, tid="t1", cfg=None, art=None):
    art = art or ArtifactRef("file", "s", "1", "sha256:" + sha256_path(src), uri=src.as_uri())
    return DeployRequest(tid, "h", art, cfg or {}, wd)


@pytest.mark.parametrize("dest", [
    "../escape", "a/../../escape", "/etc/passwd", "a/./b", "a//b", "..", ".", "a\\..\\b", "x\0y", "",
])
def test_bad_dest_rejected(drv, src, tmp_path, dest):
    wd = tmp_path / "wd"
    with pytest.raises((PathConfinementError, ConfigError)):
        drv.deploy(req(src, wd, cfg={"dest": dest}))
    assert not (tmp_path / "escape").exists()


@pytest.mark.parametrize("tid", ["../x", "a/b", "/abs", "", ".", "..", "-rf", "a b", "x\0"])
def test_bad_target_id_rejected(drv, src, tmp_path, tid):
    with pytest.raises(PathConfinementError):
        drv.deploy(req(src, tmp_path / "wd", tid=tid))


def test_symlinked_payload_dir_escape(drv, src, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "wd" / "local_fs" / "t1"
    root.mkdir(parents=True)
    (root / "payload").symlink_to(outside)
    with pytest.raises(PathConfinementError):
        drv.deploy(req(src, tmp_path / "wd"))
    assert list(outside.iterdir()) == []


def test_symlinked_dest_component_escape(drv, src, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    payload = tmp_path / "wd" / "local_fs" / "t1" / "payload"
    payload.mkdir(parents=True)
    (payload / "link").symlink_to(outside)
    with pytest.raises(PathConfinementError):
        drv.deploy(req(src, tmp_path / "wd", cfg={"dest": "link/file"}))
    assert list(outside.iterdir()) == []


def test_dangling_symlink_dest_escape(drv, src, tmp_path):
    payload = tmp_path / "wd" / "local_fs" / "t1" / "payload"
    payload.mkdir(parents=True)
    victim = tmp_path / "victim"
    (payload / "s.txt").symlink_to(victim)
    with pytest.raises(PathConfinementError):
        drv.deploy(req(src, tmp_path / "wd"))
    assert not victim.exists()


def test_symlink_inside_source_directory_rejected(drv, tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("s3cret")
    d = tmp_path / "d"
    d.mkdir()
    (d / "ok").write_text("1")
    (d / "link").symlink_to(secret)
    art = ArtifactRef("directory", "d", "1", "sha256:" + "0" * 64, uri=d.as_uri())
    with pytest.raises(PathConfinementError):
        drv.deploy(req(None, tmp_path / "wd", art=art))
    assert not (tmp_path / "wd").exists()


def test_relative_source_uri_rejected(drv, src, tmp_path):
    art = ArtifactRef("file", "s", "1", "sha256:" + "0" * 64, uri="../s.txt")
    with pytest.raises(ConfigError):
        drv.deploy(req(src, tmp_path / "wd", art=art))


def _h(path, tid="t1"):
    return DeploymentHandle("local_fs", tid, "h", str(path), "x")


def test_destroy_refuses_forged_handles(drv, tmp_path):
    keep = tmp_path / "keep" / "t1"
    keep.mkdir(parents=True)
    (keep / "precious").write_text("x")
    for bad in (_h(keep), _h(tmp_path / "keep" / ".." / "keep" / "t1"), _h("relative/t1"),
                _h(tmp_path), _h("/", "t1")):
        with pytest.raises(PathConfinementError):
            drv.destroy(bad)
    assert (keep / "precious").exists()


def test_destroy_refuses_unmarked_dir_in_local_fs_subdir(drv, tmp_path):
    victim = tmp_path / "wd" / "local_fs" / "t1"
    victim.mkdir(parents=True)
    (victim / "user_data").write_text("x")
    with pytest.raises(PathConfinementError):
        drv.destroy(_h(victim))
    assert (victim / "user_data").exists()


def test_destroy_does_not_follow_symlinked_root(drv, src, tmp_path):
    target = tmp_path / "real"
    target.mkdir()
    (target / "state.json").write_text("{}")
    (target / "data").write_text("x")
    link_parent = tmp_path / "wd" / "local_fs"
    link_parent.mkdir(parents=True)
    (link_parent / "t1").symlink_to(target)
    with pytest.raises(PathConfinementError):
        drv.destroy(_h(link_parent / "t1"))
    assert (target / "data").exists()


def test_handle_ops_validate(drv, tmp_path):
    for fn in (drv.status, drv.logs, lambda h: drv.exec(h, ["ls"])):
        with pytest.raises(PathConfinementError):
            fn(_h("/etc"))
