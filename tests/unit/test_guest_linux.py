"""TC-05: linux_libvirt guest argv/env, via a recording FakeRunner (offline)."""

import pytest

from devenv.guests import ConfigError, GuestHandle, GuestProvisionRequest
from devenv.guests.linux_libvirt import EXAMPLES, make_test_driver
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = "/fake/lin-devvm"


class RecRunner(FakeRunner):
    """FakeRunner that also records env and scripts lin-devvm responses."""

    def __init__(self):
        super().__init__(self._handle, tools={"bash"})
        self.envs: list[dict] = []

    def _handle(self, argv):
        if argv[0].endswith("provision.sh"):
            return RunResult(0, "provisioned", "")
        if argv[0] == "bash":  # destroy wrapper
            return RunResult(0, "destroyed", "")
        if argv[0].endswith("vm.sh"):
            sub = argv[1]
            if sub == "status":
                return RunResult(0, "running\nguest: DONE\n", "")
            if sub in {"wait", "destroy"}:
                return RunResult(0, "", "")
            if sub == "ssh":
                return RunResult(0, "Linux", "")
        return RunResult(1, "", "unexpected " + " ".join(argv))

    def run(self, argv, *, timeout_s=120, cwd=None, env=None):
        self.envs.append(dict(env or {}))
        return super().run(argv, timeout_s=timeout_s, cwd=cwd, env=env)


@pytest.fixture
def rr():
    return RecRunner()


@pytest.fixture
def drv(rr):
    return make_test_driver(rr)


def handle(name="lin-t1"):
    return GuestHandle("linux_libvirt", "h1", name, "127.0.0.1:2400", "/tmp/devenv-test-vms/" + name)


def test_provision_argv_and_env(drv, rr):
    h = drv.provision(EXAMPLES[0])
    assert rr.calls[0] == [f"{ROOT}/provision.sh"]
    env = rr.envs[0]
    assert env["GUEST"] == "ubuntu" and env["VM_NAME"] == EXAMPLES[0].name
    assert env["ROLE"] == "dev" and env["VM_RAM_MB"] == "8192"
    assert h.driver == "linux_libvirt" and h.name == EXAMPLES[0].name


def test_provision_force_flag(drv, rr):
    drv.provision(EXAMPLES[1])
    assert rr.calls[0] == [f"{ROOT}/provision.sh", "--force"]
    assert rr.envs[0]["GUEST"] == "fedora" and rr.envs[0]["ROLE"] == "ai"


def test_wait_ready_uses_vm_wait(drv, rr):
    drv.wait_ready(handle(), timeout_s=30)
    assert rr.calls == [[f"{ROOT}/vm.sh", "wait"]]
    assert rr.envs[0]["VM_NAME"] == "lin-t1" and rr.envs[0]["WAIT_TIMEOUT"] == "30"


def test_status_ready(drv):
    st = drv.status(handle())
    assert (st.phase, st.healthy) == ("ready", True)


def test_ssh_argv(drv, rr):
    res = drv.ssh(handle(), ["uname", "-a"])
    assert rr.calls == [[f"{ROOT}/vm.sh", "ssh", "uname", "-a"]]
    assert res.exit_code == 0 and res.stdout == "Linux"


def test_destroy_twice_idempotent(drv, rr):
    h = handle()
    drv.destroy(h)
    drv.destroy(h)
    assert len(rr.calls) == 2 and all(c[0] == "bash" for c in rr.calls)


@pytest.mark.parametrize("bad", ["", "Bad_Name", "1abc", "has space", "a;rm -rf", "x" * 64])
def test_invalid_name_raises_config_error(drv, rr, bad):
    req = GuestProvisionRequest("h1", bad, "amd64", "ubuntu", "dev", 1024, 1, 10)
    with pytest.raises(ConfigError):
        drv.provision(req)
    with pytest.raises(ConfigError):
        drv.wait_ready(handle(bad), timeout_s=1)
    assert rr.calls == []
