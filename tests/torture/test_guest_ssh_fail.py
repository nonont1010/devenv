"""TC-18: guest SSH / backing-tool failures surface as typed errors; status never raises."""

import pytest

from devenv.guests import DependencyFault, GuestHandle, GuestTimeout, MissingToolError
from devenv.guests.linux_libvirt import EXAMPLES, LinuxLibvirtDriver, make_test_driver
from devenv.orchestrators.runner import FakeRunner, RunResult

H = GuestHandle("linux_libvirt", "h1", "lin-t1", "127.0.0.1:2400", "/nonexistent/devenv-test/lin-t1")


def fail(code, err="boom"):
    return make_test_driver(FakeRunner(lambda argv: RunResult(code, "", err), tools={"bash"}))


def test_ssh_failure_returns_exit_code_not_raise():
    res = fail(255, "ssh: connect refused").ssh(H, ["true"])
    assert res.exit_code == 255


def test_ssh_timeout_typed():
    with pytest.raises(GuestTimeout):
        fail(124).ssh(H, ["true"])


def test_wait_ready_failure_typed():
    with pytest.raises(DependencyFault):
        fail(1).wait_ready(H, timeout_s=1)


def test_provision_failure_typed():
    with pytest.raises(DependencyFault):
        fail(1).provision(EXAMPLES[0])


def test_status_failure_is_unknown_not_raise():
    st = fail(1).status(H)
    assert (st.phase, st.healthy) == ("unknown", False)


def test_missing_tool_root(monkeypatch):
    monkeypatch.delenv("DEVENV_LIN_DEVVM_ROOT", raising=False)
    with pytest.raises(MissingToolError):
        LinuxLibvirtDriver(FakeRunner(tools=set())).wait_ready(H, timeout_s=1)
