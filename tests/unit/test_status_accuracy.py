"""``status`` says running only when the backend confirms it."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from devenv.orchestrators import kubernetes, libvirt
from devenv.orchestrators.runner import FakeRunner, RunResult


def _status(mod, driver_for, handler, tmp_path):
    good = mod.make_test_driver()
    example = next(e for e in mod.EXAMPLES if not e.dry_run)
    handle = good.deploy(replace(example, workdir=tmp_path)).handle
    st = driver_for(handler).status(handle)
    return st.phase, st.healthy


def _libvirt(handler):
    return libvirt.LibvirtDriver(FakeRunner(handler, tools={"virsh", "bash"}), tool_root="/fake/devvm")


@pytest.mark.parametrize("result,expected", [
    (RunResult(0, "running\nguest: DONE\n", ""), ("running", True)),
    (RunResult(0, "shut off\n\n", ""), ("stopped", False)),
    (RunResult(0, "paused\n", ""), ("degraded", False)),
    (RunResult(1, "", "error: failed to get domain 'x'"), ("failed", False)),
    (RunResult(1, "", "failed to connect to the hypervisor"), ("unknown", False)),
])
def test_libvirt_status_reads_hypervisor_state(tmp_path, result, expected) -> None:
    assert _status(libvirt, _libvirt, lambda argv: result, tmp_path) == expected


def _k8s(handler):
    return kubernetes.KubernetesDriver(runner=FakeRunner(handler, tools={"kubectl"}))


def _doc(want: int, ready: int) -> RunResult:
    return RunResult(0, json.dumps({"spec": {"replicas": want}, "status": {"readyReplicas": ready}}), "")


@pytest.mark.parametrize("result,expected", [
    (_doc(2, 2), ("running", True)),
    (_doc(2, 1), ("degraded", False)),
    (_doc(2, 0), ("pending", False)),
    (_doc(0, 0), ("stopped", False)),
    (RunResult(1, "", 'Error from server (NotFound): deployments.apps "x" not found'), ("failed", False)),
    (RunResult(1, "", "Unable to connect to the server"), ("unknown", False)),
    (RunResult(0, "[]", ""), ("unknown", False)),
])
def test_kubernetes_status_reads_the_cluster(tmp_path, result, expected) -> None:
    assert _status(kubernetes, _k8s, lambda argv: result, tmp_path) == expected
