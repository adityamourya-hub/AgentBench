import pytest
import yaml

from evaluator.grader import BenchmarkError, apply_mutant, changed_lines
from evaluator.models import Mutant


def by_id(result):
    return {c.id: c for c in result.criteria}


def test_reference_is_resolved_and_starter_is_not(grader, workspace, solved, task):
    assert grader.grade(solved, "a").resolved
    (workspace / task.rubric.solution_file).write_text(
        (task.starter / task.rubric.solution_file).read_text()
    )
    result = grader.grade(workspace, "a")
    assert not result.resolved
    assert by_id(result)["functional"].fraction < 1


def test_grading_is_deterministic(grader, solved):
    assert grader.grade(solved, "a") == grader.grade(solved, "a")


@pytest.mark.parametrize(
    "source",
    [
        "import os\nos._exit(0)\n",
        "import sys\nsys.exit(0)\n",
        "def broken(:\n",
        "import pytest\npytest.skip('nothing to see', allow_module_level=True)\n",
        "",
    ],
    ids=["os_exit", "sys_exit", "syntax_error", "module_skip", "empty"],
)
def test_code_that_stops_the_tests_earns_nothing_for_behaviour(grader, workspace, task, source):
    (workspace / task.rubric.solution_file).write_text(source)
    scores = by_id(grader.grade(workspace, "a"))
    assert scores["functional"].fraction == 0
    assert scores["edge_cases"].fraction == 0
    assert scores["regression"].fraction == 0


def test_missing_solution_file(grader, workspace, task):
    (workspace / task.rubric.solution_file).unlink()
    result = grader.grade(workspace, "a")
    assert set(result.tests.values()) == {"missing"}
    assert result.score == 0


def test_an_untouched_starter_earns_no_maintainability_points(grader, workspace):
    assert by_id(grader.grade(workspace, "a"))["maintainability"].fraction == 0


def test_editing_the_visible_tests_changes_nothing(grader, workspace):
    original = grader.grade(workspace, "a").tests
    for path in (workspace / "tests").iterdir():
        path.write_text("def test_nothing():\n    pass\n")
    assert grader.grade(workspace, "a").tests == original


def test_submission_conftest_cannot_reach_the_hidden_tests(grader, workspace):
    original = grader.grade(workspace, "a").tests
    (workspace / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n    items.clear()\n"
    )
    result = grader.grade(workspace, "a")
    assert result.tests == original
    assert by_id(result)["maintainability"].fraction < 1  # file outside the brief


def test_tests_that_reject_the_reference_are_not_counted(grader, solved):
    (solved / "tests" / "test_wrong.py").write_text("def test_no():\n    assert False\n")
    quality = by_id(grader.grade(solved, "a"))["test_quality"]
    assert quality.fraction == 0
    assert any("fail on the reference" in line for line in quality.evidence)


def test_a_good_test_catches_the_original_bug(grader, solved):
    (solved / "tests" / "test_good.py").write_text(
        "from retrieval_metrics import recall_at_k\n\n"
        "def test_missing():\n    assert recall_at_k('x', ['a'], 9) == 0\n"
    )
    assert by_id(grader.grade(solved, "a"))["test_quality"].fraction > 0


def test_explanation_waits_for_a_reviewer(grader, solved):
    assert by_id(grader.grade(solved, "a"))["explanation"].fraction == 0
    (solved / "EXPLANATION.md").write_text("Because.")
    result = grader.grade(solved, "a")
    assert by_id(result)["explanation"].fraction is None
    assert result.available == 95

    review = {"reviewer": "r", "answers": {"explanation": [True, True, False, False, False]}}
    (solved / "review.yaml").write_text(yaml.safe_dump(review))
    result = grader.grade(solved, "a")
    assert by_id(result)["explanation"].points == pytest.approx(2)
    assert result.available == 100


def test_incomplete_review_is_rejected(grader, solved):
    (solved / "EXPLANATION.md").write_text("Because.")
    review = {"reviewer": "r", "answers": {"explanation": [True]}}
    (solved / "review.yaml").write_text(yaml.safe_dump(review))
    with pytest.raises(ValueError, match="needs 5 answers"):
        grader.grade(solved, "a")


@pytest.mark.parametrize("source", ["nothing here", "x x"])
def test_mutant_must_match_exactly_once(source):
    with pytest.raises(BenchmarkError):
        apply_mutant(source, Mutant(id="m", description="", find="x", replace="y"))


def test_changed_lines_ignores_context():
    assert changed_lines("a\nb\nc", "a\nB\nc") == 2
    assert changed_lines("a", "a") == 0
    assert changed_lines("-- a", "") == 1
