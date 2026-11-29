"""Load and schema-validate a PipelineSpec YAML document."""

from __future__ import annotations

from pathlib import Path

import yaml

from devenv.core.errors import DevenvError
from devenv.core.schema import validate


def load_pipeline(path: Path) -> dict:
    path = Path(path)
    try:
        text = path.read_text()
    except OSError as exc:
        raise DevenvError("invalid_input", f"cannot read pipeline {path}: {exc}") from exc
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise DevenvError("invalid_input", f"pipeline {path}: invalid YAML: {exc}") from exc
    validate(doc, "pipeline")
    return doc
