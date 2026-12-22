import shutil
import sqlite3
import sys

import pytest
import yaml

from evaluator.cli import main
from evaluator.models import CriterionScore, GradeResult, Rubric
from evaluator.report import render
from evaluator.store import ResultStore

from .conftest import ROOT


def result(agent="a", **changes):
    values = {
        "task_id": "t",
        "agent": agent,
        "task_fingerprint": "f",
        "resolved": False,
        "criteria": [
            CriterionScore(id="x", name="X", weight=95, fraction=0.5, evidence=["1/2 passed"]),
            CriterionScore(id="y", name="Y", weight=5, fraction=None),
        ],
        "tests": {"s::one": "passed", "s::two": "missing"},
    }
    return GradeResult(**values | changes)


def test_store_round_trip_returns_the_latest_grade(tmp_path):
    store = ResultStore(tmp_path / "r.sqlite")
    store.save(result())
    newer = result(resolved=True, reviewer="me", review_notes="fine")
    store.save(newer)
    store.save(result("b"))
    assert store.latest() == [newer, result("b")]


def test_a_failed_save_leaves_nothing_behind(tmp_path):
    store = ResultStore(tmp_path / "r.sqlite")
    with pytest.raises(sqlite3.IntegrityError):
        store.save(result(tests={"s::one": "not an outcome"}))
    assert store.latest() == []


def test_report_shows_unreviewed_points_as_unreviewed():
    text = render([result(), result("b")], {})
    assert "| t | a | **no** | 47.5 / 95 |" in text
    assert "| Y | not reviewed | not reviewed |" in text


def test_rubric_weights_must_sum_to_100(task):
    data = task.rubric.model_dump()
    data["criteria"][0]["weight"] = 41
    with pytest.raises(ValueError, match="sum to 100"):
        Rubric.model_validate(data)


@pytest.fixture
def repo(tmp_path, task):
    shutil.copytree(ROOT / "tasks" / task.id, tmp_path / "repo" / "tasks" / task.id)
    return tmp_path / "repo"


def test_cli_run_grade_and_report(repo, task):
    fix = (task.reference / task.rubric.solution_file).as_posix()
    code = f"import shutil; shutil.copy({fix!r}, '.'); open('EXPLANATION.md', 'w').write('x')"
    agents = {"good": {"command": [sys.executable, "-c", code]}, "bad": {"command": ["false"]}}
    (repo / "agents.yaml").write_text(yaml.safe_dump(agents))

    assert main(["--root", str(repo), "run", task.id, "--agent", "good"]) == 0
    assert main(["--root", str(repo), "run", task.id, "--agent", "bad"]) == 1
    assert main(["--root", str(repo), "grade", "--check"]) == 0
    assert main(["--root", str(repo), "report"]) == 0
    report = (repo / "results" / "REPORT.md").read_text()
    assert f"| {task.id} | good | yes |" in report
    assert "bad" not in report

    solution = repo / "results" / "submissions" / "good" / task.id / task.rubric.solution_file
    solution.write_text("")
    assert main(["--root", str(repo), "grade", "--check"]) == 1


def test_cli_rejects_agent_names_that_are_paths(repo, task, tmp_path):
    with pytest.raises(SystemExit):
        main(["--root", str(repo), "submit", task.id, str(tmp_path), "--agent", "../x"])
