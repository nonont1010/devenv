"""Smoke: package imports and version."""

import devenv


def test_import_devenv() -> None:
    assert devenv.__version__ == "0.1.0"