import pytest

from devenv.core.errors import DevenvError
from devenv.pipeline import load_pipeline, pipeline_status

REPO = __import__("pathlib").Path(__file__).resolve().parents[2]

GOOD = """apiVersion: devenv/v1
kind: Pipeline
metadata: {name: t1}
spec:
  stages:
    - {name: quick, type: verify_script, verify: scripts/verify.sh --quick}
"""


def test_load_valid(tmp_path):
    p = tmp_path / "p.yaml"
    p.write_text(GOOD)
    assert load_pipeline(p)["metadata"]["name"] == "t1"


def test_load_self_pipeline():
    assert load_pipeline(REPO / "pipelines/devenv-self.yaml")["metadata"]["name"] == "devenv-self"


def test_rejects_bad_kind(tmp_path):
    p = tmp_path / "p.yaml"
    p.write_text(GOOD.replace("kind: Pipeline", "kind: Nope"))
    with pytest.raises(DevenvError) as e:
        load_pipeline(p)
    assert e.value.code == "invalid_input"


def test_rejects_empty_stages(tmp_path):
    p = tmp_path / "p.yaml"
    p.write_text("apiVersion: devenv/v1\nkind: Pipeline\nmetadata: {name: t}\nspec: {stages: []}\n")
    with pytest.raises(DevenvError):
        load_pipeline(p)


def test_rejects_missing_file_and_bad_yaml(tmp_path):
    with pytest.raises(DevenvError):
        load_pipeline(tmp_path / "nope.yaml")
    p = tmp_path / "bad.yaml"
    p.write_text("a: [unclosed")
    with pytest.raises(DevenvError):
        load_pipeline(p)


def test_status_unknown(tmp_path):
    assert pipeline_status("zzz", workdir=tmp_path)["status"] == "unknown"
