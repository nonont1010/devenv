"""Docker driver: dry-run (no daemon) always; real daemon test skipped if unavailable."""

import os
import shutil
import subprocess
import uuid

import pytest

from devenv.orchestrators import ArtifactRef, ConfigError, DeployRequest, MissingToolError
from devenv.orchestrators.docker import DockerDriver, DRIVER
from devenv.orchestrators.runner import FakeDocker, FakeRunner

ART = ArtifactRef("oci_image", "img", "1", "sha256:" + "b" * 64, uri="oci://registry.invalid/img:1")


def mk(cfg=None, **kw):
    return DeployRequest("t", "h", kw.pop("artifact", ART), cfg or {}, kw.pop("workdir", None) or __import__("pathlib").Path("/tmp/x"), **kw)


def test_dry_run_real_driver_needs_no_docker(monkeypatch):
    monkeypatch.setenv("PATH", "")  # prove no binary needed
    r = DRIVER.deploy(mk({"ports": {"80": 8080}}, dry_run=True))
    assert r.endpoints == {"tcp/80": "127.0.0.1:8080"}
    plan = r.warnings[0]
    assert "docker run -d --name devenv-h-t" in plan and "127.0.0.1:8080:80" in plan


def test_run_argv_shape():
    fd = FakeDocker()
    DockerDriver(runner=fd).deploy(mk({"env": {"A": "b c"}, "command": ["sleep", "1"], "restart": "always"}))
    run = next(c for c in fd.calls if c[1] == "run")
    assert run[0] == "docker" and "-d" in run
    assert run[run.index("--restart") + 1] == "always"
    assert run[-3:] == ["registry.invalid/img:1", "sleep", "1"]
    assert "A=b c" in run  # single argv element, no shell


@pytest.mark.parametrize("cfg", [
    {"bogus": 1}, {"ports": {"x": 1}}, {"ports": {"80": 70000}}, {"env": {"bad key": "v"}},
    {"env": {"A": 1}}, {"command": "ls"}, {"restart": "sometimes"},
])
def test_bad_config(cfg):
    with pytest.raises(ConfigError):
        DockerDriver(runner=FakeDocker()).deploy(mk(cfg))


def test_bad_inputs():
    d = DockerDriver(runner=FakeDocker())
    with pytest.raises(ConfigError):
        d.deploy(mk(artifact=ArtifactRef("file", "x", "1", ART.digest, uri="file:///x")))
    with pytest.raises(ConfigError):
        d.deploy(mk(artifact=ArtifactRef("oci_image", "x", "1", ART.digest, uri="oci://-v /:/host")))
    with pytest.raises(ConfigError):
        d.deploy(DeployRequest("t; rm", "h", ART, {}, __import__("pathlib").Path("/tmp")))


def test_missing_tool_reported_not_skipped():
    d = DockerDriver(runner=FakeRunner(tools=set()))
    with pytest.raises(MissingToolError) as ei:
        d.deploy(mk())
    assert ei.value.code == "missing_tool"
    from devenv.orchestrators import HostRecord
    assert d.doctor(HostRecord("h")) == ["missing_tool: docker"]


def test_status_mapping():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    h = d.deploy(mk()).handle
    assert d.status(h).phase == "running"
    fd.containers[h.id].update(status="exited", exit=3)
    st = d.status(h)
    assert (st.phase, st.healthy) == ("failed", False)
    fd.containers[h.id].update(status="exited", exit=0)
    assert d.status(h).phase == "stopped"


def test_logs_and_exec_validation():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    h = d.deploy(mk()).handle
    assert "line1" in d.logs(h, since="10m", tail=5)
    with pytest.raises(ConfigError):
        d.logs(h, since="--follow")
    with pytest.raises(ConfigError):
        d.logs(h, tail=-1)
    with pytest.raises(ConfigError):
        d.exec(h, ["--privileged"])
    assert d.exec(h, ["echo", "hi"]).stdout == "exec-out"


def _daemon_ok() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        return subprocess.run(["docker", "version", "-f", "{{.Server.Version}}"],
                              capture_output=True, timeout=10).returncode == 0
    except Exception:
        return False


IMAGE = os.environ.get("DEVENV_TEST_DOCKER_IMAGE", "alpine:latest")


def _image_local() -> bool:
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


@pytest.mark.skipif(not _daemon_ok(), reason="docker daemon not available")
def test_real_docker_lifecycle():
    if not _image_local():
        pytest.skip(f"image {IMAGE} not present locally (not pulling)")
    d = DockerDriver()
    tid = "it" + uuid.uuid4().hex[:8]
    art = ArtifactRef("oci_image", IMAGE, "x", "sha256:" + "c" * 64, uri="oci://" + IMAGE)
    req = DeployRequest(tid, "ci", art, {"command": ["sleep", "60"]}, __import__("pathlib").Path("/tmp"))
    h = d.deploy(req).handle
    try:
        assert d.status(h).phase == "running"
        assert d.deploy(req).handle == h
        assert d.exec(h, ["echo", "hello"]).stdout.strip() == "hello"
    finally:
        d.destroy(h, force=True)
    d.destroy(h)
    assert d.status(h).phase == "stopped"
