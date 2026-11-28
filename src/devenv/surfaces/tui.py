"""Textual TUI surface for devenv. All data flows through ``dispatch(Command(...))``.

Pure helpers (``*_rows``, ``resolve_paths``, ``status_text`` ...) do not need a terminal
and are importable without textual installed; only ``build_app``/``main`` need it.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devenv.core.dispatch import Command, dispatch

__all__ = [
    "host_rows", "target_rows", "orchestrator_rows", "guest_rows", "doctor_lines",
    "missing_tools_for", "status_text", "resolve_paths", "build_app", "main",
]

_REPO_ROOT = Path(__file__).resolve().parents[3]
INSTALL_HINT = "textual is not installed: pip/uv install devenv[tui]"

HOST_COLS = ("id", "host_type", "os_family", "arch")
TARGET_COLS = ("id", "kind", "os", "arch", "orchestrator")
ORCH_COLS = ("name", "maturity")
GUEST_COLS = ("name", "maturity")


# ------------------------------------------------------------ pure helpers
def _rows(env: dict[str, Any], key: str, cols: Sequence[str]) -> list[tuple[str, ...]]:
    if not env.get("ok"):
        return []
    items = (env.get("data") or {}).get(key) or []
    return [tuple(str(it.get(c, "")) for c in cols) for it in items]


def host_rows(env: dict[str, Any]) -> list[tuple[str, ...]]:
    return _rows(env, "hosts", HOST_COLS)


def target_rows(env: dict[str, Any]) -> list[tuple[str, ...]]:
    return _rows(env, "targets", TARGET_COLS)


def orchestrator_rows(env: dict[str, Any]) -> list[tuple[str, ...]]:
    return _rows(env, "orchestrators", ORCH_COLS)


def guest_rows(env: dict[str, Any]) -> list[tuple[str, ...]]:
    return _rows(env, "guests", GUEST_COLS)


def missing_tools_for(env: dict[str, Any], host_id: str | None = None) -> dict[str, list[str]]:
    """Map host id -> missing tools from a ``doctor`` envelope (optionally one host)."""
    if not env.get("ok"):
        return {}
    out = {r["host"]: list(r.get("missing_tools", [])) for r in (env.get("data") or {}).get("hosts", [])}
    return {host_id: out.get(host_id, [])} if host_id else out


def doctor_lines(env: dict[str, Any]) -> list[tuple[str, str]]:
    """Doctor report as (style, text) lines; style is a Rich style name."""
    if not env.get("ok"):
        return [("bold red", _error_text(env))]
    lines: list[tuple[str, str]] = []
    for r in (env.get("data") or {}).get("hosts", []):
        lines.append(("bold green" if r.get("ok") else "bold yellow",
                      f"{r['host']}  {'ok' if r.get('ok') else 'missing tools'}"))
        missing = set(r.get("missing_tools", []))
        for t in r.get("checked_tools", []):
            lines.append(("red", f"  MISSING  {t}") if t in missing else ("green", f"  ok       {t}"))
        lines.extend(("dim", f"  note: {w}") for w in r.get("warnings", []))
        lines.append(("", ""))
    return lines or [("dim", "no hosts")]


def _error_text(env: dict[str, Any]) -> str:
    err = env.get("error") or {}
    return f"{err.get('code', 'error')}: {err.get('message', '')}"


def status_text(env: dict[str, Any] | None) -> str:
    if env is None:
        return "ready"
    state = "ok" if env.get("ok") else "FAIL"
    s = f"{env.get('command', '?')}: {state} exit_code={env.get('exit_code', '?')}"
    return s if env.get("ok") else f"{s}  {_error_text(env)}"


def resolve_paths(root: str | Path | None, local: str | Path | None) -> tuple[Path, Path | None]:
    """Root defaults to the repo root; local defaults to config/devenv.local.yaml if present."""
    r = Path(root).resolve() if root else _REPO_ROOT
    if local:
        return r, Path(local).resolve()
    cand = r / "config" / "devenv.local.yaml"
    return r, cand if cand.is_file() else None


# ------------------------------------------------------------ app
def build_app(root: Path | None = None, local: Path | None = None):
    """Construct the Textual App (imports textual lazily)."""
    from rich.text import Text
    from textual.app import App, ComposeResult
    from textual.containers import Horizontal
    from textual.widgets import DataTable, Footer, Header, Label, Static, TabbedContent, TabPane

    class DevenvApp(App):
        TITLE = "devenv"
        CSS = """
        Screen { background: #0b0f10; }
        Header { background: #0e3b3b; color: #7fffd4; }
        Footer { background: #0e3b3b; }
        DataTable { height: 1fr; background: #0b0f10; }
        DataTable > .datatable--header { background: #12292b; color: cyan; text-style: bold; }
        DataTable > .datatable--cursor { background: #1f6f5c; color: white; }
        .detail { height: 40%; border-top: solid #1f6f5c; padding: 0 1; overflow-y: auto; }
        .half { width: 1fr; height: 1fr; border: solid #1f6f5c; }
        .half Label { color: cyan; text-style: bold; padding: 0 1; }
        #status { dock: bottom; height: 1; background: #12292b; color: #7fffd4; padding: 0 1; }
        #status.fail { color: #ff6b6b; }
        #doctor-view { padding: 0 1; height: 1fr; overflow-y: auto; }
        """
        BINDINGS = [
            ("1", "tab('hosts')", "Hosts"),
            ("2", "tab('targets')", "Targets"),
            ("3", "tab('drivers')", "Drivers"),
            ("4", "tab('doctor')", "Doctor"),
            ("d", "doctor", "Doctor (host)"),
            ("r", "refresh", "Refresh"),
            ("q", "quit", "Quit"),
        ]

        def __init__(self) -> None:
            super().__init__()
            self.root, self.local = resolve_paths(root, local)
            self.last_env: dict[str, Any] | None = None
            self.doctor_env: dict[str, Any] | None = None

        # -- data
        def run_cmd(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
            env = dispatch(Command(name, args or {}), root=self.root, local_path=self.local)
            self.last_env = env
            status = self.query_one("#status", Static)
            status.update(status_text(env))
            status.set_class(not env.get("ok"), "fail")
            return env

        def compose(self) -> ComposeResult:
            yield Header()
            with TabbedContent(initial="hosts"):
                with TabPane("Hosts", id="hosts"):
                    yield DataTable(id="hosts-table", cursor_type="row", zebra_stripes=True)
                    yield Static("press d to run doctor for the selected host", id="hosts-detail", classes="detail")
                with TabPane("Targets", id="targets"):
                    yield DataTable(id="targets-table", cursor_type="row", zebra_stripes=True)
                    yield Static("press enter on a target for details", id="targets-detail", classes="detail")
                with TabPane("Drivers", id="drivers"):
                    with Horizontal():
                        with Horizontal(classes="half"):
                            yield Label("orchestrators")
                            yield DataTable(id="orch-table", cursor_type="row", zebra_stripes=True)
                        with Horizontal(classes="half"):
                            yield Label("guests")
                            yield DataTable(id="guests-table", cursor_type="row", zebra_stripes=True)
                with TabPane("Doctor", id="doctor"):
                    yield Static("", id="doctor-view")
            yield Static("ready", id="status")
            yield Footer()

        def on_mount(self) -> None:
            self.sub_title = f"{self.root}" + (f"  local={self.local.name}" if self.local else "")
            for tid, cols in (("hosts-table", HOST_COLS), ("targets-table", TARGET_COLS),
                              ("orch-table", ORCH_COLS), ("guests-table", GUEST_COLS)):
                self.query_one(f"#{tid}", DataTable).add_columns(*cols)
            self.action_refresh()

        def _fill(self, table_id: str, rows: list[tuple[str, ...]]) -> None:
            t = self.query_one(f"#{table_id}", DataTable)
            t.clear()
            for row in rows:
                t.add_row(*row, key=row[0])

        # -- actions
        def action_tab(self, name: str) -> None:
            self.query_one(TabbedContent).active = name

        def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
            tables = event.pane.query(DataTable)
            if tables:
                tables.first().focus()

        def action_refresh(self) -> None:
            self._fill("hosts-table", host_rows(self.run_cmd("hosts.list")))
            self._fill("targets-table", target_rows(self.run_cmd("targets.list")))
            self._fill("orch-table", orchestrator_rows(self.run_cmd("orchestrators.list")))
            self._fill("guests-table", guest_rows(self.run_cmd("guests.list")))
            self._render_doctor(self.run_cmd("doctor"))

        def _render_doctor(self, env: dict[str, Any]) -> None:
            self.doctor_env = env
            text = Text()
            for style, line in doctor_lines(env):
                text.append(line + "\n", style=style or None)
            self.query_one("#doctor-view", Static).update(text)

        def _selected(self, table_id: str) -> str | None:
            t = self.query_one(f"#{table_id}", DataTable)
            if t.row_count == 0:
                return None
            return str(t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value)

        def action_doctor(self) -> None:
            env = self.run_cmd("doctor")
            self._render_doctor(env)
            host = self._selected("hosts-table")
            detail = Text()
            if not env.get("ok"):
                detail.append(_error_text(env), style="bold red")
            else:
                for h, missing in missing_tools_for(env, host).items():
                    detail.append(f"{h}: ", style="bold cyan")
                    if missing:
                        detail.append("missing " + ", ".join(missing) + "\n", style="red")
                    else:
                        detail.append("no missing tools\n", style="green")
            self.query_one("#hosts-detail", Static).update(detail)

        def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
            if event.data_table.id != "targets-table":
                return
            tid = str(event.row_key.value)
            env = self.run_cmd("targets.show", {"target_id": tid})
            detail = Text()
            if env.get("ok"):
                for k, v in env["data"]["target"].items():
                    detail.append(f"{k:<24}", style="cyan")
                    detail.append(f"{v}\n")
            else:
                detail.append(_error_text(env), style="bold red")
            self.query_one("#targets-detail", Static).update(detail)

    return DevenvApp()


# ------------------------------------------------------------ entry point
def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="devenv-tui", description="devenv terminal UI")
    p.add_argument("--root", type=Path, default=None, help="repo/config root")
    p.add_argument("--local", type=Path, default=None,
                   help="path to devenv.local.yaml (default: <root>/config/devenv.local.yaml if present)")
    ns = p.parse_args(list(argv) if argv is not None else None)
    try:
        import textual  # noqa: F401
    except ImportError:
        print(INSTALL_HINT, file=sys.stderr)
        sys.exit(2)
    build_app(ns.root, ns.local).run()
    return 0


if __name__ == "__main__":
    main()
