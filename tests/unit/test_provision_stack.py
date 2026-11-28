"""Provisioner stack resolution."""

from __future__ import annotations

import pytest

from devenv.core.errors import DevenvError
from devenv.provision import ALL_COMPONENTS, DEFAULT_STACK, resolve_stack

CFG = ["rust", "go", "java", "python"]


def test_catalog():
    assert set(DEFAULT_STACK) == set(CFG)
    assert set(ALL_COMPONENTS) == set(CFG) | {"c", "cpp", "csharp", "goose"}


@pytest.mark.parametrize("req", [None, []])
def test_defaults_from_config(req):
    assert resolve_stack(req, CFG) == CFG


def test_requested_overrides_dedupes_and_preserves_order():
    assert resolve_stack(["goose", "go", "goose", "c"], CFG) == ["goose", "go", "c"]


def test_unknown_component_invalid_input():
    with pytest.raises(DevenvError) as ei:
        resolve_stack(["rust", "cobol"], CFG)
    assert ei.value.code == "invalid_input"


def test_unknown_in_config_default_invalid_input():
    with pytest.raises(DevenvError) as ei:
        resolve_stack(None, ["nope"])
    assert ei.value.code == "invalid_input"
