import pytest

from devenv.orchestrators import DeploymentHandle
from devenv.orchestrators.docker import DockerDriver
from devenv.orchestrators.local_fs import LocalFsDriver, EXAMPLES as FS_EX
from devenv.orchestrators.docker import EXAMPLES as DK_EX
from devenv.orchestrators.runner import FakeDocker, FakeRunner
from dataclasses import replace


def test_local_fs_destroy_twice(tmp_path):
    d = LocalFsDriver(runner=FakeRunner(tools=set()))
    req = replace(FS_EX[0], workdir=tmp_path)
    h = d.deploy(req).handle
    d.destroy(h)
    assert not (tmp_path / "local_fs" / req.target_id).exists()
    d.destroy(h)
    d.destroy(h, force=True)


def test_local_fs_destroy_never_deployed(tmp_path):
    d = LocalFsDriver()
    d.destroy(DeploymentHandle("local_fs", "t1", "h", str(tmp_path / "local_fs" / "t1"), "x"))


def test_docker_destroy_twice_and_missing():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    h = d.deploy(replace(DK_EX[1])).handle
    assert h.id in fd.containers
    d.destroy(h)
    assert h.id not in fd.containers
    d.destroy(h)
    d.destroy(h, force=True)
    d.destroy(DeploymentHandle("docker", "x", "h", "devenv-never-existed", "x"))
