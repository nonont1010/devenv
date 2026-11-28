"""TC-SEC-02, TC-SEC-03: no literal secrets in config; env-only injection."""

from __future__ import annotations

from pathlib import Path

import pytest

from devenv.core.config import find_secret_violations, load_config, resolve_secret
from devenv.core.errors import DevenvError

ROOT = Path(__file__).resolve().parents[2]


def _repo(tmp_path: Path, base: str, local: str | None = None) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "devenv.yaml").write_text(base)
    if local is not None:
        (tmp_path / "config" / "devenv.local.yaml").write_text(local)
    return tmp_path


@pytest.mark.parametrize(
    "key", ["password", "db_password", "API_SECRET", "github_token", "private_key", "Token"]
)
def test_literal_secret_value_rejected(tmp_path: Path, key: str) -> None:
    repo = _repo(tmp_path, f"spec:\n  svc:\n    {key}: hunter2\n")
    with pytest.raises(DevenvError) as ei:
        load_config(repo)
    assert ei.value.code == "invalid_input"
    assert key in (ei.value.path or "")
    assert "hunter2" not in ei.value.message  # never echo the value


def test_literal_secret_in_local_overlay_rejected(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  a: 1\n", "spec:\n  hosts:\n    - id: x\n      password: pw\n")
    with pytest.raises(DevenvError) as ei:
        load_config(repo)
    assert "hosts[0].password" in (ei.value.path or "")


def test_secret_refs_with_env_and_path_env_ok(tmp_path: Path) -> None:
    repo = _repo(
        tmp_path,
        "spec:\n  secret_refs:\n    registry_token:\n      env: DEVENV_REGISTRY_TOKEN\n"
        "    ssh_key_path:\n      path_env: DEVENV_SSH_KEY_PATH\n"
        "    kc:\n      env: X_KUBE\n      keychain: true\n",
    )
    load_config(repo)


def test_env_name_suffix_key_with_env_var_name_ok(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  REGISTRY_TOKEN_ENV: DEVENV_REGISTRY_TOKEN\n")
    load_config(repo)


def test_secret_ref_env_must_be_env_var_name(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  secret_refs:\n    t:\n      env: ghp_abcdefghijklmnop\n")
    with pytest.raises(DevenvError):
        load_config(repo)


def test_secret_refs_as_literal_string_rejected(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "spec:\n  secret_refs:\n    t: abc123\n")
    with pytest.raises(DevenvError):
        load_config(repo)


def test_empty_placeholder_allowed(tmp_path: Path) -> None:
    load_config(_repo(tmp_path, 'spec:\n  password: ""\n  token:\n'))


def test_policy_words_allowed() -> None:
    cfg = load_config(ROOT, local_path=ROOT / "x.yaml")
    assert cfg.spec["policy"]["secrets_in_repo"] == "forbid"


def test_pem_block_rejected_anywhere(tmp_path: Path) -> None:
    pem = "-----BEGIN " + "RSA PRIVATE KEY-----"
    with pytest.raises(DevenvError):
        load_config(_repo(tmp_path, f'spec:\n  note: "{pem}"\n'))


def test_known_cloud_key_shape_rejected_anywhere(tmp_path: Path) -> None:
    fake_aws = "AKIA" + "ABCDEFGHIJKLMNOP"
    with pytest.raises(DevenvError):
        load_config(_repo(tmp_path, f"spec:\n  note: {fake_aws}\n"))


def test_find_secret_violations_pure() -> None:
    v = find_secret_violations({"spec": {"a": [{"password": "x"}], "b": {"env": "OK_NAME"}}})
    assert v == ["spec.a[0].password"]


def test_numeric_and_bool_not_flagged() -> None:
    assert find_secret_violations({"token_ttl": 5, "use_secret": True}) == []


def test_committed_config_is_clean() -> None:
    load_config(ROOT, local_path=ROOT / "x.yaml")


# ---- TC-SEC-03: runtime resolution --------------------------------------


def _cfg(tmp_path: Path):
    repo = _repo(
        tmp_path,
        "spec:\n  secret_refs:\n    registry_token:\n      env: DEVENV_REGISTRY_TOKEN\n"
        "    github_token:\n      env: GITHUB_TOKEN\n      alt_env: [GH_TOKEN]\n"
        "    ssh_key_path:\n      path_env: DEVENV_SSH_KEY_PATH\n",
    )
    return load_config(repo)


def test_missing_token_env_is_authz(tmp_path: Path) -> None:
    with pytest.raises(DevenvError) as ei:
        resolve_secret(_cfg(tmp_path), "registry_token", environ={})
    assert ei.value.code in {"authz", "missing_tool"}
    assert "DEVENV_REGISTRY_TOKEN" in ei.value.message


def test_resolve_from_environ(tmp_path: Path) -> None:
    got = resolve_secret(_cfg(tmp_path), "registry_token", environ={"DEVENV_REGISTRY_TOKEN": "v"})
    assert got == "v"


def test_alt_env_used(tmp_path: Path) -> None:
    got = resolve_secret(_cfg(tmp_path), "github_token", environ={"GH_TOKEN": "g"})
    assert got == "g"


def test_path_env(tmp_path: Path) -> None:
    got = resolve_secret(_cfg(tmp_path), "ssh_key_path", environ={"DEVENV_SSH_KEY_PATH": "/k"})
    assert got == "/k"


def test_empty_env_value_counts_as_missing(tmp_path: Path) -> None:
    with pytest.raises(DevenvError):
        resolve_secret(_cfg(tmp_path), "registry_token", environ={"DEVENV_REGISTRY_TOKEN": ""})


def test_unknown_secret_ref(tmp_path: Path) -> None:
    with pytest.raises(DevenvError) as ei:
        resolve_secret(_cfg(tmp_path), "nope", environ={})
    assert ei.value.code == "invalid_input"
