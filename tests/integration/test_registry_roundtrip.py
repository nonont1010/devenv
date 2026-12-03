"""Integration: tmp_path publish → pull roundtrip."""

from pathlib import Path

from devenv.registry import default_root, publish, pull


def test_registry_roundtrip(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    root = default_root(repo)
    src = tmp_path / "artifact.tgz"
    payload = b"integration-payload-" + b"\x00\xff" + b"end"
    src.write_bytes(payload)

    published = publish(
        src=src,
        name="team/tool",
        version="2.3.1",
        kind="file",
        platform="linux/amd64",
        repo_root=repo,
    )
    assert (root / "blobs" / "sha256" / published.digest.split(":")[1]).is_file()
    assert (root / "refs" / "team" / "tool" / "2.3.1.json").is_file()
    assert published.platform == "linux/amd64"

    dest = tmp_path / "restored" / "artifact.tgz"
    pulled = pull(name="team/tool", dest=dest, repo_root=repo)
    assert dest.read_bytes() == payload
    assert pulled.digest == published.digest
    assert pulled.name == "team/tool"
    assert pulled.version == "2.3.1"

    # latest version when version omitted
    publish(src=src, name="team/tool", version="2.3.2", repo_root=repo)
    latest_dest = tmp_path / "latest.bin"
    latest = pull(name="team/tool", dest=latest_dest, repo_root=repo)
    assert latest.version == "2.3.2"
