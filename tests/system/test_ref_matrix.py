"""TC-23: reference deploy matrix — dry-run across orchestrators; digests recorded.

Offline by default (dry_run + FakeRunner where needed). Live cells are opt-in
via ``DEVENV_SYSTEM=1`` and are skipped with a visible reason when unavailable.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from devenv.orchestrators.docker import DockerDriver
from devenv.orchestrators.kubernetes import KubernetesDriver
from devenv.orchestrators.local_fs import LocalFsDriver
from devenv.orchestrators.qemu_bsd import QemuBsdDriver
from devenv.orchestrators.runner import FakeRunner
from devenv.orchestrators.types import ArtifactRef, DeployRequest


def _digest_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _matrix_out(workdir: Path) -> Path:
    return workdir / "system" / "matrix.json"


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    wd = tmp_path / "workdir"
    wd.mkdir()
    return wd


def test_ref_matrix_dry_run_records_digests(workdir: Path) -> None:
    """Offline reference matrix: dry-run local_fs/docker/k8s/qemu_bsd; write digests."""
    payload = b"devenv-ref-matrix-payload\n"
    src = workdir / "artifact.bin"
    src.write_bytes(payload)
    digest = _digest_bytes(payload)

    file_art = ArtifactRef("file", "ref/matrix", "0.1.0", digest, uri=src.resolve().as_uri())
    oci_art = ArtifactRef(
        "oci_image",
        "ref/matrix",
        "0.1.0",
        digest,
        uri="oci://registry.invalid/ref/matrix:0.1.0",
    )
    vm_art = ArtifactRef("vm_image", "freebsd-base", "0.1.0", digest)

    cells: list[dict] = []

    lf = LocalFsDriver()
    r = lf.deploy(
        DeployRequest(
            "local.fs",
            "ci",
            file_art,
            {"dest": "out/artifact.bin"},
            workdir,
            dry_run=True,
        )
    )
    assert r.handle.orchestrator == "local_fs"
    cells.append(
        {
            "target": "local.fs",
            "orchestrator": "local_fs",
            "digest": file_art.digest,
            "mode": "dry_run",
            "handle_id": r.handle.id,
        }
    )

    dk = DockerDriver(runner=FakeRunner(tools=set()))
    r = dk.deploy(
        DeployRequest("linux.amd64.docker", "ci", oci_art, {}, workdir, dry_run=True)
    )
    assert any("docker" in w for w in r.warnings)
    cells.append(
        {
            "target": "linux.amd64.docker",
            "orchestrator": "docker",
            "digest": oci_art.digest,
            "mode": "dry_run",
            "handle_id": r.handle.id,
        }
    )

    k8s = KubernetesDriver(runner=FakeRunner(tools=set()))
    r = k8s.deploy(
        DeployRequest(
            "k8s-ref",
            "ci",
            oci_art,
            {"namespace": "default", "name": "ref-matrix", "replicas": 1},
            workdir,
            dry_run=True,
        )
    )
    assert any("dry-run" in w for w in r.warnings)
    cells.append(
        {
            "target": "k8s.default",
            "orchestrator": "kubernetes",
            "digest": oci_art.digest,
            "mode": "dry_run",
            "handle_id": r.handle.id,
        }
    )

    bsd = QemuBsdDriver(
        runner=FakeRunner(tools={"qemu-system-x86_64", "bash"}),
        tool_root="/fake/win-devvm",
        check_platform=False,
    )
    r = bsd.deploy(
        DeployRequest(
            "bsd-ref",
            "ci",
            vm_art,
            {"vm_name": "bsd-ref", "guest": "freebsd"},
            workdir,
            dry_run=True,
        )
    )
    cells.append(
        {
            "target": "freebsd.amd64.qemu",
            "orchestrator": "qemu_bsd",
            "digest": vm_art.digest,
            "mode": "dry_run",
            "handle_id": r.handle.id,
        }
    )

    out = _matrix_out(workdir)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"artifact_digest": digest, "cells": cells}
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")

    loaded = json.loads(out.read_text())
    assert loaded["artifact_digest"] == digest
    assert len(loaded["cells"]) == 4
    digests = {c["digest"] for c in loaded["cells"]}
    assert digests == {digest}
    names = {c["orchestrator"] for c in loaded["cells"]}
    assert names == {"local_fs", "docker", "kubernetes", "qemu_bsd"}


def test_ref_matrix_live_local_fs_opt_in(workdir: Path, tmp_path: Path, require_live_lab) -> None:
    """Live local_fs deploy when operator opts in (confined under tmp workdir)."""
    payload = b"live-ref-matrix\n"
    src = tmp_path / "live.bin"
    src.write_bytes(payload)
    digest = _digest_bytes(payload)
    art = ArtifactRef("file", "ref/live", "0.1.0", digest, uri=src.resolve().as_uri())
    d = LocalFsDriver()
    req = DeployRequest(
        "local.fs",
        "local",
        art,
        {"dest": "out/live.bin"},
        workdir,
    )
    result = d.deploy(req)
    try:
        target = Path(result.handle.id) / "payload" / "out" / "live.bin"
        assert target.is_file()
        assert target.read_bytes() == payload
        status = d.status(result.handle)
        assert status.phase == "running"
        assert status.healthy is True
    finally:
        d.destroy(result.handle)
        d.destroy(result.handle)


def test_ref_matrix_repo_root_exists(repo_root: Path) -> None:
    """Sanity: system tests run from the devenv checkout."""
    assert (repo_root / "config" / "devenv.yaml").is_file()
