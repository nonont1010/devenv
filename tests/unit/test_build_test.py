"""Unit tests for standalone build / test commands."""

from __future__ import annotations

from pathlib import Path

from devenv.core.dispatch import Command, dispatch
from devenv.core.envelope import validate_envelope
from devenv.orchestrators.runner import FakeRunner, RunResult

ROOT = Path(__file__).resolve().parents[2]


def test_build_dry_run() -> None:
    env = dispatch(
        Command(
            "build",
            {
                "name": "demo",
                "version": "0.1.0",
                "artifact": "out.bin",
                "command": "echo hi",
                "dry_run": True,
            },
        ),
        root=ROOT,
    )
    validate_envelope(env)
    assert env["ok"] is True
    assert env["data"]["dry_run"] is True


def test_build_with_fake_runner(tmp_path: Path) -> None:
    out = tmp_path / "art.bin"

    def _handler(argv: list[str]) -> RunResult:
        out.write_bytes(b"built")
        return RunResult(0, "ok", "")

    runner = FakeRunner(handler=_handler)
    env = dispatch(
        Command(
            "build",
            {
                "name": "pkg",
                "version": "1.0.0",
                "artifact": str(out),
                "command": "make artifact",
                "_runner": runner,
            },
        ),
        root=ROOT,
        workdir=tmp_path,
    )
    validate_envelope(env)
    assert env["ok"] is True
    assert env["data"]["artifact"]["digest"].startswith("sha256:")
    assert env["data"]["published"] is False


def test_build_publish_local(tmp_path: Path) -> None:
    out = tmp_path / "art.bin"
    out.write_bytes(b"publish-me")
    reg = tmp_path / "reg"
    env = dispatch(
        Command(
            "build",
            {
                "name": "pkg",
                "version": "2.0.0",
                "artifact": str(out),
                "publish": True,
                "root": str(reg),
            },
        ),
        root=ROOT,
    )
    validate_envelope(env)
    assert env["ok"] is True
    assert env["data"]["published"] is True
    assert (reg / "refs" / "pkg" / "2.0.0.json").is_file()


def test_test_with_fake_pass() -> None:
    runner = FakeRunner(
        handler=lambda argv: RunResult(0, "PASS 1/1 0s\n", ""),
    )
    env = dispatch(Command("test", {"quick": True, "_runner": runner}), root=ROOT)
    validate_envelope(env)
    assert env["ok"] is True
    assert env["data"]["passed"] is True
    assert env["data"]["line"].startswith("PASS")


def test_test_with_fake_fail() -> None:
    runner = FakeRunner(
        handler=lambda argv: RunResult(1, "FAIL 1/1: unit -> target/verify/unit/fail.txt\n", ""),
    )
    env = dispatch(Command("test", {"tier": "unit", "_runner": runner}), root=ROOT)
    validate_envelope(env)
    assert env["ok"] is False
    assert env["error"]["code"] == "partial_state"
    assert env["data"]["passed"] is False
