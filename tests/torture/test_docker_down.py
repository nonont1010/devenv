"""Docker unavailable / flaky: errors are typed, status never raises."""

import pytest

from devenv.orchestrators import (
    ArtifactRef, DeployRequest, DeploymentHandle, DriverUnavailableError, MissingToolError,
    OrchestratorError,
)
from devenv.orchestrators.docker import DockerDriver, EXAMPLES as DK_EX
from devenv.orchestrators.runner import FakeDocker, FakeRunner, RunResult

H = DeploymentHandle("docker", "t", "h", "devenv-h-t", "x")


def test_daemon_down_deploy_raises_typed():
    d = DockerDriver(runner=FakeDocker(daemon_up=False))
    with pytest.raises(DriverUnavailableError) as ei:
        d.deploy(DK_EX[1])
    assert ei.value.code == "backend_unavailable"


def test_daemon_down_status_is_unknown_not_raise():
    st = DockerDriver(runner=FakeDocker(daemon_up=False)).status(H)
    assert (st.phase, st.healthy) == ("unknown", False)


def test_daemon_down_dry_run_still_works():
    fd = FakeDocker(daemon_up=False)
    assert DockerDriver(runner=fd).deploy(DK_EX[0]).warnings
    assert fd.calls == []


def test_daemon_down_destroy_raises_unless_forced():
    d = DockerDriver(runner=FakeDocker(daemon_up=False))
    with pytest.raises(DriverUnavailableError):
        d.destroy(H)
    d.destroy(H, force=True)


def test_daemon_down_exec_and_logs_raise():
    d = DockerDriver(runner=FakeDocker(daemon_up=False))
    with pytest.raises(DriverUnavailableError):
        d.exec(H, ["ls"])
    with pytest.raises(DriverUnavailableError):
        d.logs(H)


def test_daemon_dies_between_calls():
    fd = FakeDocker()
    d = DockerDriver(runner=fd)
    h = d.deploy(DK_EX[1]).handle
    fd.daemon_up = False
    assert d.status(h).phase == "unknown"
    fd.daemon_up = True
    assert d.status(h).phase == "running"


def test_timeout_maps_to_orchestrator_error():
    d = DockerDriver(runner=FakeRunner(lambda a: RunResult(124, "", "timeout")))
    with pytest.raises(OrchestratorError, match="timed out"):
        d.deploy(DK_EX[1])


def test_binary_vanishes_127():
    d = DockerDriver(runner=FakeRunner(lambda a: RunResult(127, "", "no such file")))
    with pytest.raises(MissingToolError):
        d.deploy(DK_EX[1])
    assert d.status(H).phase == "unknown"


def test_runner_oserror_wrapped():
    class Boom(FakeRunner):
        def run(self, argv, **kw):
            raise PermissionError("denied")
    d = DockerDriver(runner=Boom())
    with pytest.raises(DriverUnavailableError):
        d.deploy(DK_EX[1])
    assert d.status(H).healthy is False


def test_garbage_inspect_output():
    d = DockerDriver(runner=FakeRunner(lambda a: RunResult(0, "not json", "")))
    with pytest.raises(OrchestratorError):
        d.deploy(DK_EX[1])


def test_run_failure_surface():
    def h(argv):
        if argv[1] == "inspect":
            return RunResult(1, "[]", "Error: No such object")
        return RunResult(125, "", "pull access denied")
    with pytest.raises(OrchestratorError, match="pull access denied"):
        DockerDriver(runner=FakeRunner(h)).deploy(DK_EX[1])
