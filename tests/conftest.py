from pathlib import Path

import pytest

from evaluator.grader import TaskGrader
from evaluator.models import load_tasks
from evaluator.runner import export_workspace

ROOT = Path(__file__).resolve().parents[1]
TASKS = load_tasks(ROOT / "tasks")


@pytest.fixture(scope="session")
def task():
    return TASKS["retrieval_metrics"]


@pytest.fixture(scope="session")
def grader(task):
    return TaskGrader(task)


@pytest.fixture
def workspace(task, tmp_path):
    path = tmp_path / "workspace"
    export_workspace(task, path)
    return path


@pytest.fixture
def solved(task, workspace):
    name = task.rubric.solution_file
    (workspace / name).write_text((task.reference / name).read_text())
    return workspace
