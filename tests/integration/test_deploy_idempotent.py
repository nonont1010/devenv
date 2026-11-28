"""Identical deploys are no-ops; changed digests/config replace."""

import os
from dataclasses import replace

from devenv.orchestrators import ArtifactRef, DeployRequest
from devenv.orchestrators.docker import DockerDriver, EXAMPLES as DK_EX
from devenv.orchestrators.local_fs import LocalFsDriver, sha256_path
from devenv.orchestrators.runner import FakeDocker, FakeRunner


def test_local_fs_noop_when_identical(tmp_path):
    src = tmp_path / "f.txt"
    src.write_text("x")
    art = ArtifactRef("file", "f.txt", "1", "sha256:" + sha256_path(src), uri=src.as_uri())
    req = DeployRequest("t", "h", art, {}, tmp_path / "wd")
    d = LocalFsDriver(runner=FakeRunner(tools=set()))
    r1 = d.deploy(req)
    payload = tmp_path / "wd/local_fs/t/payload/f.txt"
    ino, mt = payload.stat().st_ino, payload.stat().st_mtime_ns
    log1 = d.logs(r1.handle)
    r2 = d.deploy(req)
    assert r2.handle == r1.handle
    assert (payload.stat().st_ino, payload.stat().st_mtime_ns) == (ino, mt)
    assert d.logs(r2.handle) == log1  # nothing new logged


def test_local_fs_config_change_moves_dest(tmp_path):
    src = tmp_path / "f.txt"
    src.write_text("x")
    art = ArtifactRef("file", "f.txt", "1", "sha256:" + sha256_path(src), uri=src.as_uri())
    d = LocalFsDriver()
    d.deploy(DeployRequest("t", "h", art, {"dest": "a"}, tmp_path / "wd"))
    h = d.deploy(DeployRequest("t", "h", art, {"dest": "b"}, tmp_path / "wd")).handle
    assert d.status(h).healthy
    assert (tmp_path / "wd/local_fs/t/payload/b").exists()


def runs(fd):
    return [c for c in fd.calls if c[1] == "run"]


def test_docker_identical_deploy_runs_once():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    r1 = d.deploy(DK_EX[1])
    r2 = d.deploy(DK_EX[1])
    assert r1.handle == r2.handle
    assert len(runs(fd)) == 1


def test_docker_changed_config_replaces_atomically():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    d.deploy(DK_EX[1])
    new = replace(DK_EX[1], config={**DK_EX[1].config, "env": {"MODE": "prod"}})
    d.deploy(new)
    assert len(runs(fd)) == 2
    assert any(c[1] == "rm" for c in fd.calls)
    assert len(fd.containers) == 1


def test_docker_stopped_same_digest_is_started_not_recreated():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    h = d.deploy(DK_EX[1]).handle
    fd.containers[h.id]["status"] = "exited"
    d.deploy(DK_EX[1])
    assert len(runs(fd)) == 1 and any(c[1] == "start" for c in fd.calls)
    assert d.status(h).phase == "running"


def test_docker_dry_run_makes_no_calls():
    fd = FakeDocker()
    r = DockerDriver(runner=fd).deploy(DK_EX[0])
    assert fd.calls == [] and "dry-run" in r.warnings[0]
