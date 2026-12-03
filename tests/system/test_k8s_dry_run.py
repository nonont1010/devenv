"""TC-25: kubernetes dry-run — ok offline; live cluster dry-run is a counted skip."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from devenv.orchestrators.kubernetes import KubernetesDriver
from devenv.orchestrators.runner import FakeRunner, SubprocessRunner
from devenv.orchestrators.types import ArtifactRef, DeployRequest

DIGEST = "sha256:" + ("d" * 64)
ART = ArtifactRef(
    "oci_image",
    "ref/k8s",
    "0.1.0",
    DIGEST,
    uri="oci://registry.invalid/ref/k8s:0.1.0",
)


def test_k8s_dry_run_offline(tmp_path: Path) -> None:
    """dry_run never needs kubectl or a cluster (FakeRunner with empty tools)."""
    d = KubernetesDriver(runner=FakeRunner(tools=set()))
    result = d.deploy(
        DeployRequest(
            "k8s-sys",
            "ci",
            ART,
            {"namespace": "default", "name": "sys-dry", "replicas": 1},
            tmp_path,
            dry_run=True,
        )
    )
    assert result.handle.orchestrator == "kubernetes"
    assert result.handle.target_id == "k8s-sys"
    assert any("dry-run" in w for w in result.warnings)
    assert "kubectl" in " ".join(result.warnings)


def _cluster_reachable() -> bool:
    if not shutil.which("kubectl"):
        return False
    kc = os.environ.get("DEVENV_KUBECONFIG", "").strip()
    if not kc or not Path(kc).expanduser().is_file():
        return False
    try:
        r = subprocess.run(
            ["kubectl", "version", "--client=true"],
            capture_output=True,
            timeout=15,
            env={**os.environ, "KUBECONFIG": str(Path(kc).expanduser())},
        )
        return r.returncode == 0
    except Exception:
        return False


def test_k8s_live_dry_run_or_counted_skip(tmp_path: Path, require_live_lab) -> None:
    """With opt-in lab: client dry-run if kubeconfig present; else counted skip."""
    if not _cluster_reachable():
        pytest.skip(
            "kubectl/DEVENV_KUBECONFIG unavailable — counted skip (TC-25)"
        )

    d = KubernetesDriver(runner=SubprocessRunner())
    result = d.deploy(
        DeployRequest(
            "k8s-sys-live",
            "local",
            ART,
            {"namespace": "default", "name": "devenv-sys-dry", "replicas": 1},
            tmp_path,
            dry_run=True,
        )
    )
    assert any("dry-run" in w for w in result.warnings)

    probe = subprocess.run(
        [
            "kubectl",
            "create",
            "deployment",
            "devenv-sys-dry-probe",
            "--image=registry.invalid/ref/k8s:0.1.0",
            "--dry-run=client",
            "-o",
            "name",
            "-n",
            "default",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env={
            **os.environ,
            "KUBECONFIG": str(Path(os.environ["DEVENV_KUBECONFIG"]).expanduser()),
        },
    )
    assert probe.returncode == 0, probe.stderr
    assert "deployment" in probe.stdout.lower()
