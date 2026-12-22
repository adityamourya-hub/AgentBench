import pytest

from evaluator.validate import validate_task

from .conftest import TASKS


@pytest.mark.parametrize("name", sorted(TASKS))
def test_task_is_sound(name):
    assert validate_task(TASKS[name]) == []


@pytest.mark.parametrize("name", sorted(TASKS))
def test_brief_does_not_mention_hidden_material(name):
    brief = (TASKS[name].root / "brief.md").read_text().lower()
    assert "hidden" not in brief and "mutant" not in brief
