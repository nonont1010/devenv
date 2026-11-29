"""TC-06: a verify stage is ok iff verify prints PASS (skipped != passed)."""

import json
from pathlib import Path

from devenv.orchestrators.runner import RunResult
from devenv.pipeline import pipeline_status, run_pipeline

REPO = Path(__file__).resolve().parents[2]

YAML = """apiVersion: devenv/v1
kind: Pipeline
metadata: {name: t6}
spec:
  stages:
    - {name: quick, type: verify_script, verify: scripts/verify.sh --quick, timeout_s: 5}
    - {name: unit, type: unit, command: echo hi}
    - {name: publish, type: publish}
"""


def _pipe(tmp_path, text=YAML):
    p = tmp_path / "p.yaml"
    p.write_text(text)
    return p


def _runner(first: RunResult, calls=None):
    def run(argv, *, cwd=None, timeout_s=120, env=None):
        if calls is not None:
            calls.append((argv, cwd, timeout_s))
        return first if argv[0] == "scripts/verify.sh" else RunResult(0, "hi\n")

    return run


def test_pass_line_ok(tmp_path):
    calls = []
    rep = run_pipeline(_pipe(tmp_path), root=tmp_path, workdir=tmp_path / "wd",
                       runner=_runner(RunResult(0, "PASS 1/1 0s\n"), calls))
    d = rep.to_dict()
    assert rep.ok
    assert [s["status"] for s in d["stages"]] == ["passed", "passed", "skipped"]
    assert d["stages"][0]["detail"] == "PASS 1/1 0s"
    assert calls[0] == (["scripts/verify.sh", "--quick"], tmp_path, 5)
    assert pipeline_status("t6", workdir=tmp_path / "wd")["ok"] is True
    assert (tmp_path / "wd/pipelines/t6/events.log").read_text().count("stage end") == 3


def test_exit0_without_pass_fails(tmp_path):
    rep = run_pipeline(_pipe(tmp_path), root=tmp_path, workdir=tmp_path / "wd",
                       runner=_runner(RunResult(0, "SKIP 0/0\n")))
    assert not rep.ok
    assert rep.stages[0].detail == "verify gate did not report PASS (skipped≠passed)"
    assert len(rep.stages) == 1  # stop_on_fail


def test_exit1_fails_and_continue(tmp_path):
    rep = run_pipeline(_pipe(tmp_path), root=tmp_path, workdir=tmp_path / "wd",
                       runner=_runner(RunResult(1, "PASS 1/1\n", "boom")), stop_on_fail=False)
    assert not rep.ok
    assert rep.stages[0].exit_code == 1 and not rep.stages[0].ok
    assert len(rep.stages) == 3
    st = json.loads((tmp_path / "wd/pipelines/t6/state.json").read_text())
    assert st["ok"] is False


def test_unconfigured_required_stage_fails(tmp_path):
    text = YAML.replace("{name: unit, type: unit, command: echo hi}", "{name: unit, type: unit}")
    rep = run_pipeline(_pipe(tmp_path, text), root=tmp_path, workdir=tmp_path / "wd",
                       runner=_runner(RunResult(0, "PASS 1/1\n")), stop_on_fail=False)
    assert not rep.stages[1].ok and "invalid_input" in rep.stages[1].detail


def test_self_pipeline_with_fake_runner(tmp_path):
    rep = run_pipeline(REPO / "pipelines/devenv-self.yaml", root=REPO, workdir=tmp_path,
                       runner=lambda argv, **kw: RunResult(0, "PASS 3/3 1s\n"))
    assert rep.ok and rep.name == "devenv-self"
