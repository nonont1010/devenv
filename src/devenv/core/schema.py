"""JSON-schema validation against spec contracts (host, target, capacity, envelope)."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .errors import DevenvError

_CONTRACTS_REL = Path("spec") / "01-software-dev-environment" / "contracts"


def contracts_dir() -> Path:
    """Directory holding *.schema.json. Override with DEVENV_CONTRACTS_DIR."""
    env = os.environ.get("DEVENV_CONTRACTS_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        cand = parent / _CONTRACTS_REL
        if cand.is_dir():
            return cand
    raise DevenvError("internal", "contracts directory not found; set DEVENV_CONTRACTS_DIR")


@lru_cache(maxsize=None)
def _validator(name: str) -> Draft202012Validator:
    path = contracts_dir() / f"{name}.schema.json"
    try:
        schema = json.loads(path.read_text())
    except OSError as exc:
        raise DevenvError("internal", f"cannot read schema {name}: {exc}") from exc
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _pointer(parts: Any) -> str:
    out = ""
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out


def validate(instance: Any, name: str) -> None:
    """Validate *instance* against contracts/<name>.schema.json; raise invalid_input."""
    errors = sorted(_validator(name).iter_errors(instance), key=lambda e: list(map(str, e.absolute_path)))
    if not errors:
        return
    first = errors[0]
    path = _pointer(first.absolute_path)
    where = path or "<root>"
    # jsonschema messages can echo instance values; fine for non-secret shapes, and
    # config is secret-scanned before schema validation.
    raise DevenvError("invalid_input", f"{name} schema: {where}: {first.message}", path=path or None)


def validate_host(record: dict) -> None:
    validate(record, "host")


def validate_target(record: dict) -> None:
    validate(record, "target")


def validate_capacity(record: dict) -> None:
    validate(record, "capacity")
