"""Checks the tasks themselves. A benchmark that cannot fail a bad answer measures nothing."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .grader import BenchmarkError, TaskGrader, apply_mutant
from .models import Grader, Task
from .runner import EXPLANATION, export_workspace

REQUIRED = ["brief.md", "evaluation.md", "starter", "reference_solution", "tests", "hidden_tests"]


def validate_task(task: Task) -> list[str]:
    missing = [name for name in REQUIRED if not (task.root / name).exists()]
    if missing:
        return [f"missing {name}" for name in missing]
    try:
        grader = TaskGrader(task)  # raises unless the reference passes everything
        return (
            _check_starter(task, grader)
            + _check_reference(task, grader)
            + _check_mutants(task, grader)
        )
    except BenchmarkError as error:
        return [str(error)]


def _check_starter(task: Task, grader: TaskGrader) -> list[str]:
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp) / "ws"
        export_workspace(task, workspace)
        result = grader.grade(workspace, "starter")
    if any(o != "passed" for t, o in result.tests.items() if t.startswith("visible::")):
        problems.append("starter fails its own visible tests, which gives the bug away")
    if not any(o != "passed" for t, o in result.tests.items() if t.startswith("functional::")):
        problems.append("starter passes every functional test, so there is nothing to fix")
    clean, detail = grader._check_lint(task.starter / task.rubric.solution_file)
    if not clean:
        problems.append(f"starter fails the lint check: {detail}")
    for score, criterion in zip(result.criteria, task.rubric.criteria, strict=True):
        if criterion.grader is Grader.MUTATION and score.fraction:
            problems.append(f"visible tests already catch wrong solutions: {score.evidence}")
    return problems


def _check_reference(task: Task, grader: TaskGrader) -> list[str]:
    """Reference code plus the hidden tests must earn every automatic point."""
    with tempfile.TemporaryDirectory() as tmp:
        ideal = Path(tmp) / "ideal"
        export_workspace(task, ideal)
        name = task.rubric.solution_file
        (ideal / name).write_text((task.reference / name).read_text())
        for path in task.hidden_tests.iterdir():
            if path.is_file():
                (ideal / "tests" / path.name).write_bytes(path.read_bytes())
        (ideal / EXPLANATION).write_text("reference")
        result = grader.grade(ideal, "reference")
    return [
        f"reference does not earn full marks for {c.id}: {c.evidence}"
        for c in result.criteria
        if c.fraction not in (None, 1.0)
    ]


def _check_mutants(task: Task, grader: TaskGrader) -> list[str]:
    problems = []
    name = task.rubric.solution_file
    reference = (task.reference / name).read_text()
    for mutant in task.rubric.mutants:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_text(apply_mutant(reference, mutant))
            outcomes = grader._hidden_outcomes(path)
        if all(outcome == "passed" for outcome in outcomes.values()):
            problems.append(f"hidden tests accept the wrong solution {mutant.id!r}")
    return problems
