"""Linux provisioner with a fake remote runner; SSH error mapping."""

from __future__ import annotations

import pytest

from devenv.core.errors import DevenvError
from devenv.core.hosts import Host
from devenv.orchestrators.runner import RunResult
from devenv.provision import DEFAULT_STACK, SshRemoteRunner, provision_host
from devenv.provision.linux import detect_distro


def _host(os_family="linux", ssh="dev@linux-rolling-01.example.invalid") -> Host:
    return Host(
        id="linux-rolling-01", host_type="t", os_family=os_family, arch="x86_64",
        roles=("workstation",), reach={"ssh": ssh}, capabilities={},
    )


class FakeRemote:
    def __init__(self, os_release="arch|", tools=(), fail_on=None):
        self.os_release = os_release
        self.tools = set(tools)
        self.fail_on = fail_on
        self.calls: list[list[str]] = []

    def run(self, argv, *, timeout_s=600):
        self.calls.append(list(argv))
        script = argv[-1]
        if "os-release" in script:
            return RunResult(0, self.os_release + "\n")
        if self.fail_on and self.fail_on in script:
            return RunResult(1, "", "boom")
        return RunResult(0, "")

    def which_remote(self, tool):
        return f"/usr/bin/{tool}" if tool in self.tools else None


def test_dry_run_plans_default_stack_without_mutation():
    r = FakeRemote()
    rep = provision_host(_host(), stack=list(DEFAULT_STACK), dry_run=True, runner=r)
    assert [c.status for c in rep.components] == ["planned"] * 4
    assert rep.distro == "arch" and rep.dry_run
    assert "pacman" in rep.components[1].detail  # go
    assert len(r.calls) == 1  # only the os-release probe
    assert rep.to_dict()["components"][0]["id"] == "rust"


def test_probe_present_is_skipped_unless_force():
    r = FakeRemote(tools={"rustc", "go", "java", "uv"})
    rep = provision_host(_host(), stack=list(DEFAULT_STACK), runner=r)
    assert [c.status for c in rep.components] == ["skipped"] * 4
    rep = provision_host(_host(), stack=["rust"], force=True, runner=r)
    assert rep.components[0].status == "ok"
    assert any("sh.rustup.rs" in c[-1] for c in r.calls)


@pytest.mark.parametrize(
    "osr,distro,needle",
    [
        ("omarchy|arch", "arch", "pacman -S"),
        ("ubuntu|debian", "ubuntu", "apt-get install"),
        ("fedora|", "fedora", "dnf install"),
    ],
)
def test_distro_families(osr, distro, needle):
    rep = provision_host(_host(), stack=["java"], dry_run=True, runner=FakeRemote(osr))
    assert rep.distro == distro
    assert needle in rep.components[0].detail


def test_component_failure_reported_not_raised():
    r = FakeRemote(fail_on="rustup")
    rep = provision_host(_host(), stack=["rust", "go"], runner=r)
    assert [c.status for c in rep.components] == ["failed", "ok"]
    assert "boom" in rep.components[0].detail


def test_unsupported_os_family_and_distro():
    with pytest.raises(DevenvError) as ei:
        provision_host(_host("macos"), stack=["rust"], runner=FakeRemote())
    assert ei.value.code == "unsupported_platform"
    with pytest.raises(DevenvError) as ei:
        detect_distro(FakeRemote("alpine|"))
    assert ei.value.code == "unsupported_platform"


def test_unknown_component_rejected():
    with pytest.raises(DevenvError) as ei:
        provision_host(_host(), stack=["cobol"], runner=FakeRemote())
    assert ei.value.code == "invalid_input"


class _Local:
    def __init__(self, res):
        self.res, self.calls = res, []

    def run(self, argv, *, timeout_s=120, cwd=None, env=None):
        self.calls.append(argv)
        return self.res


def test_ssh_publickey_denied_maps_to_authz():
    local = _Local(RunResult(255, "", "dev@x: Permission denied (publickey)."))
    runner = SshRemoteRunner(_host(), local=local)
    with pytest.raises(DevenvError) as ei:
        runner.run(["true"])
    assert ei.value.code == "authz" and ei.value.retryable
    argv = local.calls[0]
    assert argv[:5] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
    assert argv[-2] == "--" and argv[-3] == "dev@linux-rolling-01.example.invalid"


def test_ssh_unreachable_maps_to_dependency_fault():
    runner = SshRemoteRunner(_host(), local=_Local(RunResult(255, "", "Connection refused")))
    with pytest.raises(DevenvError) as ei:
        runner.run(["true"])
    assert ei.value.code == "dependency_fault" and ei.value.retryable


def test_local_host_runs_argv_directly():
    local = _Local(RunResult(0, "/usr/bin/go\n"))
    runner = SshRemoteRunner(_host(ssh="local"), local=local)
    assert runner.which_remote("go") == "/usr/bin/go"
    assert local.calls[0][0] == "bash"


def test_ssh_remote_command_is_single_quoted_bash_lc():
    local = _Local(RunResult(0))
    SshRemoteRunner(_host(), local=local).run(["bash", "-lc", "curl x | bash"])
    assert local.calls[0][-1] == "bash -lc 'curl x | bash'"
