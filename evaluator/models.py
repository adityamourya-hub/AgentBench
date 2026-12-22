"""Validated data shapes shared by the runner, grader, store and report."""

from __future__ import annotations

import hashlib
from enum import StrEnum
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Grader(StrEnum):
    HIDDEN_TESTS = "hidden_tests"
    MUTATION = "mutation"
    STATIC = "static"
    MANUAL = "manual"


class Criterion(Strict):
    id: str
    name: str
    weight: float = Field(gt=0)
    grader: Grader
    # hidden_tests: the hidden_tests/test_<suite>.py files that feed this criterion.
    suites: list[str] = []
    # manual: yes/no questions a reviewer answers.
    checklist: list[str] = []

    @model_validator(mode="after")
    def _has_inputs(self) -> Self:
        if self.grader is Grader.HIDDEN_TESTS and not self.suites:
            raise ValueError(f"criterion {self.id!r} needs at least one suite")
        if self.grader is Grader.MANUAL and not self.checklist:
            raise ValueError(f"criterion {self.id!r} needs a checklist")
        return self


class Mutant(Strict):
    """A plausible wrong fix, written as one text replacement on the reference solution."""

    id: str
    description: str
    find: str
    replace: str


class Rubric(Strict):
    id: str
    title: str
    solution_file: str
    timeout_seconds: float = Field(gt=0)
    max_changed_lines: int = Field(gt=0)
    max_complexity: int = Field(gt=0)
    criteria: list[Criterion]
    mutants: list[Mutant]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        total = sum(c.weight for c in self.criteria)
        if abs(total - 100) > 1e-9:
            raise ValueError(f"criterion weights must sum to 100, got {total}")
        for label, ids in (
            ("criterion", [c.id for c in self.criteria]),
            ("mutant", [m.id for m in self.mutants]),
        ):
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate {label} ids")
        return self


class Task(Strict):
    root: Path
    rubric: Rubric

    @classmethod
    def load(cls, root: Path) -> Task:
        rubric = Rubric.model_validate(yaml.safe_load((root / "rubric.yaml").read_text()))
        if rubric.id != root.name:
            raise ValueError(f"rubric id {rubric.id!r} does not match directory {root.name!r}")
        return cls(root=root, rubric=rubric)

    @property
    def id(self) -> str:
        return self.rubric.id

    @property
    def starter(self) -> Path:
        return self.root / "starter"

    @property
    def reference(self) -> Path:
        return self.root / "reference_solution"

    @property
    def visible_tests(self) -> Path:
        return self.root / "tests"

    @property
    def hidden_tests(self) -> Path:
        return self.root / "hidden_tests"

    def fingerprint(self) -> str:
        """Hash of everything that can change a score, so versions are never mixed."""
        digest = hashlib.sha256()
        for path in sorted(self.root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name != "evaluation.md":
                digest.update(path.relative_to(self.root).as_posix().encode() + b"\0")
                digest.update(path.read_bytes() + b"\0")
        return digest.hexdigest()[:12]


class Review(Strict):
    """A reviewer's answers for the manual criteria of one submission."""

    reviewer: str
    answers: dict[str, list[bool]]
    notes: str = ""


class CriterionScore(Strict):
    id: str
    name: str
    weight: float
    # None means "not reviewed yet"; it is never silently counted as zero or full marks.
    fraction: float | None = Field(ge=0, le=1)
    evidence: list[str] = []

    @property
    def points(self) -> float:
        return self.weight * (self.fraction or 0.0)


class GradeResult(Strict):
    task_id: str
    agent: str
    task_fingerprint: str
    resolved: bool
    criteria: list[CriterionScore]
    # "suite::test name" -> passed / failed / missing
    tests: dict[str, str]
    reviewer: str | None = None
    review_notes: str = ""

    @property
    def score(self) -> float:
        return round(sum(c.points for c in self.criteria), 2)

    @property
    def available(self) -> float:
        return sum(c.weight for c in self.criteria if c.fraction is not None)


def load_tasks(root: Path) -> dict[str, Task]:
    return {p.parent.name: Task.load(p.parent) for p in sorted(root.glob("*/rubric.yaml"))}
