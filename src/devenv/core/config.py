"""Config load/merge (config/devenv.yaml <- config/devenv.local.yaml) and secret hygiene."""

from __future__ import annotations

import copy
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import keychain
from .errors import DevenvError

SECRET_KEY_RE = re.compile(r"password|secret|token|private_key", re.I)
ENV_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
# Value-shape detectors: reject regardless of key name.
SECRET_VALUE_RES = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
)
# Non-secret policy enumerations whose *keys* mention "secret" (e.g. secrets_in_repo: forbid).
POLICY_WORDS = frozenset({"forbid", "environment_only", "keychain", "vault", "allow_env"})
REF_KEYS = ("env", "path_env")
BUILTIN_ALT_ENV = {"github_token": ["GH_TOKEN"]}


@dataclass
class Config:
    data: dict
    has_local: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def spec(self) -> dict:
        return self.data.setdefault("spec", {})


def _path(parts: list[Any]) -> str:
    out = ""
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out


def find_secret_violations(node: Any, _path_parts: list[Any] | None = None) -> list[str]:
    """Return dotted paths of literal secrets. Never returns values."""
    parts = _path_parts or []
    bad: list[str] = []
    if isinstance(node, Mapping):
        in_secret_refs = bool(parts) and parts[-1] == "secret_refs"
        for k, v in node.items():
            kp = [*parts, k]
            ks = str(k)
            if isinstance(v, str) and v != "":
                if in_secret_refs:
                    bad.append(_path(kp))  # secret_refs entries must be mappings
                elif parts and parts[-2:-1] == ["secret_refs"] and k in REF_KEYS:
                    if not ENV_NAME_RE.match(v):
                        bad.append(_path(kp))
                elif SECRET_KEY_RE.search(ks):
                    env_suffixed = ks.lower().endswith("_env") and ENV_NAME_RE.match(v)
                    policy = "policy" in parts and v in POLICY_WORDS
                    if not (env_suffixed or policy):
                        bad.append(_path(kp))
                elif any(rx.search(v) for rx in SECRET_VALUE_RES):
                    bad.append(_path(kp))
            elif isinstance(v, list) and k == "alt_env":
                for i, item in enumerate(v):
                    if not (isinstance(item, str) and ENV_NAME_RE.match(item)):
                        bad.append(_path([*kp, i]))
            else:
                bad.extend(find_secret_violations(v, kp))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            kp = [*parts, i]
            if isinstance(item, str) and any(rx.search(item) for rx in SECRET_VALUE_RES):
                bad.append(_path(kp))
            else:
                bad.extend(find_secret_violations(item, kp))
    return bad


def _check_secrets(data: Any, source: Path) -> None:
    bad = find_secret_violations(data)
    if bad:
        raise DevenvError(
            "invalid_input",
            f"{source.name}: literal secret material is forbidden at {', '.join(bad)}; "
            "use secret_refs with env:/path_env: instead",
            path=bad[0],
        )


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text())
    except OSError as exc:
        raise DevenvError("invalid_input", f"cannot read {path.name}: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise DevenvError("invalid_input", f"{path.name}: invalid YAML ({type(exc).__name__})") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise DevenvError("invalid_input", f"{path.name}: top level must be a mapping")
    _check_secrets(data, path)
    return data


def _merge_lists(base: list, over: list) -> list:
    def keyed(lst: list) -> bool:
        return bool(lst) and all(isinstance(i, dict) and "id" in i for i in lst)

    if keyed(base) and keyed(over):
        out = [copy.deepcopy(i) for i in base]
        index = {i["id"]: n for n, i in enumerate(out)}
        for item in over:
            if item["id"] in index:
                out[index[item["id"]]] = deep_merge(out[index[item["id"]]], item)
            else:
                index[item["id"]] = len(out)
                out.append(copy.deepcopy(item))
        return out
    return copy.deepcopy(over)


def deep_merge(base: Any, over: Any) -> Any:
    """Dicts merge recursively; lists of {id:..} dicts merge by id; everything else replaces."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = {k: copy.deepcopy(v) for k, v in base.items()}
        for k, v in over.items():
            out[k] = deep_merge(out[k], v) if k in out else copy.deepcopy(v)
        return out
    if isinstance(base, list) and isinstance(over, list):
        return _merge_lists(base, over)
    return copy.deepcopy(over)


def load_config(repo_root: Path | str, local_path: Path | str | None = None) -> Config:
    root = Path(repo_root)
    base_path = root / "config" / "devenv.yaml"
    if not base_path.is_file():
        raise DevenvError("invalid_input", f"missing committed config: {base_path}")
    data = _read_yaml(base_path)
    warnings: list[str] = []
    lp = Path(local_path) if local_path is not None else root / "config" / "devenv.local.yaml"
    has_local = lp.is_file()
    if has_local:
        data = deep_merge(data, _read_yaml(lp))
    else:
        warnings.append(
            f"local inventory not found ({lp.name}); no concrete hosts. "
            "Copy config/devenv.local.yaml.example to config/devenv.local.yaml "
            "and edit (gitignored)."
        )
    if not isinstance(data.get("spec", {}), dict):
        raise DevenvError("invalid_input", "spec must be a mapping", path="spec")
    return Config(data=data, has_local=has_local, warnings=warnings)


def secret_environ(
    config: Config,
    env_name: str,
    environ: Mapping[str, str] | None = None,
    *,
    runner: Any | None = None,
    platform: str | None = None,
) -> Mapping[str, str]:
    """*environ*, plus *env_name* from the OS keychain when it is unset and a ``secret_ref``
    naming it sets ``keychain: true``. ``os.environ`` itself is never modified."""
    env = os.environ if environ is None else environ
    if env.get(env_name):
        return env
    for name, ref in (config.spec.get("secret_refs") or {}).items():
        if isinstance(ref, dict) and ref.get("keychain") is True and ref.get("env") == env_name:
            val = keychain.lookup(str(name), runner=runner, platform=platform)
            if val:
                return {**env, env_name: val}
    return env


def resolve_secret(
    config: Config,
    name: str,
    environ: Mapping[str, str] | None = None,
    *,
    runner: Any | None = None,
    platform: str | None = None,
) -> str:
    """Resolve a secret_ref: environment, then the OS keychain if ``keychain: true``.
    Raises authz if neither has it (TC-SEC-03)."""
    env = os.environ if environ is None else environ
    refs = config.spec.get("secret_refs") or {}
    ref = refs.get(name)
    if not isinstance(ref, dict):
        raise DevenvError("invalid_input", f"unknown secret_ref: {name}", path=f"secret_refs.{name}")
    names: list[str] = []
    for key in REF_KEYS:
        if ref.get(key):
            names.append(ref[key])
    names += list(ref.get("alt_env") or []) + BUILTIN_ALT_ENV.get(name, [])
    if not names:
        raise DevenvError("invalid_input", f"secret_ref {name} declares no env/path_env")
    for n in names:
        val = env.get(n)
        if val:
            return val
    if ref.get("keychain") is True:
        val = keychain.lookup(name, runner=runner, platform=platform)
        if val:
            return val
    raise DevenvError(
        "authz",
        f"secret_ref {name} unavailable: set environment variable {names[0]}",
        path=f"secret_refs.{name}",
    )
