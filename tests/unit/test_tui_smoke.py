"""Smoke tests for the Textual TUI surface (headless; no real terminal)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

pytest.importorskip("textual")

from devenv.core.dispatch import Command, dispatch  # noqa: E402
from devenv.surfaces import tui  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "lab.local.yaml"


def run(name, args=None):
    return dispatch(Command(name, args or {}), root=ROOT, local_path=FIXTURE)


def test_host_rows_from_dispatch() -> None:
    rows = tui.host_rows(run("hosts.list"))
    assert len(rows) == 4
    assert all(len(r) == 4 for r in rows)
    assert "apple-ws-01" in {r[0] for r in rows}
    assert ("apple-ws-01", "apple_silicon_workstation", "macos", "arm64") in rows


def test_rows_empty_on_error_envelope() -> None:
    bad = run("nope")
    assert tui.host_rows(bad) == []
    assert "FAIL" in tui.status_text(bad) and "exit_code=2" in tui.status_text(bad)


def test_other_rows_and_doctor() -> None:
    assert ("local.fs", "filesystem", "any", "any", "local_fs") in tui.target_rows(run("targets.list"))
    assert all(len(r) == 2 for r in tui.orchestrator_rows(run("orchestrators.list")))
    assert tui.guest_rows(run("guests.list"))
    env = dispatch(Command("doctor", {"_which": lambda t: None}), root=ROOT, local_path=FIXTURE)
    missing = tui.missing_tools_for(env)
    assert missing["apple-ws-01"] and tui.missing_tools_for(env, "apple-ws-01").keys() == {"apple-ws-01"}
    styles = {s for s, _ in tui.doctor_lines(env)}
    assert "red" in styles
    assert tui.status_text(env).startswith("doctor: ok exit_code=0")


def test_resolve_paths(tmp_path: Path) -> None:
    assert tui.resolve_paths(tmp_path, None) == (tmp_path.resolve(), None)
    (tmp_path / "config").mkdir()
    loc = tmp_path / "config" / "devenv.local.yaml"
    loc.write_text("x: 1\n")
    assert tui.resolve_paths(tmp_path, None)[1] == loc.resolve()
    assert tui.resolve_paths(tmp_path, FIXTURE)[1] == FIXTURE.resolve()


def test_app_headless_pilot() -> None:
    from textual.widgets import DataTable, Static

    async def go() -> None:
        app = tui.build_app(ROOT, FIXTURE)
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.query_one("#hosts-table", DataTable).row_count == 4
            assert app.query_one("#targets-table", DataTable).row_count >= 1
            assert app.query_one("#orch-table", DataTable).row_count >= 1
            await pilot.press("d")
            await pilot.pause()
            assert app.last_env and app.last_env["command"] == "doctor"
            assert "doctor: ok" in str(app.query_one("#status", Static).render())
            await pilot.press("2", "enter")
            await pilot.pause()
            assert app.last_env["command"] == "targets show"

    asyncio.run(go())


def test_main_without_textual(monkeypatch, capsys) -> None:
    import builtins

    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "textual":
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    with pytest.raises(SystemExit) as e:
        tui.main([])
    assert e.value.code == 2
    assert "devenv[tui]" in capsys.readouterr().err
