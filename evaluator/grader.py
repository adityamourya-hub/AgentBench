"""Turns a finished submission into a scored result with evidence for every point."""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from .models import Criterion, CriterionScore, Grader, GradeResult, Mutant, Review, Task
from .runner import EXPLANATION, run_pytest, sandbox

REVIEW_FILE = "review.yaml"
RUFF_RULES = "E,F,B,C901"


class BenchmarkError(RuntimeError):
    """The benchmark itself is broken, so no score may be produced."""


def _suite_of(nodeid: str) -> str:
    return Path(nodeid.split("::", 1)[0]).stem.removeprefix("test_")


def apply_mutant(source: str, mutant: Mutant) -> str:
    if source.count(mutant.find) != 1:
        raise BenchmarkError(f"mutant {mutant.id!r} must match the reference exactly once")
    return source.replace(mutant.find, mutant.replace)


class TaskGrader:
    def __init__(self, task: Task) -> None:
        self.task = task
        self.name = task.rubric.solution_file
        self.timeout = task.rubric.timeout_seconds
        # The reference run defines which tests must exist. A submission that crashes, hangs or
        # skips is then marked "missing" instead of shrinking the denominator.
        reference = self._run(task.reference / self.name, task.hidden_tests)
        visible = self._run(task.reference / self.name, task.visible_tests)
        for label, run in (("hidden", reference), ("visible", visible)):
            if not run.outcomes or run.timed_out or run.passed() != set(run.outcomes):
                raise BenchmarkError(
                    f"{task.id}: reference solution fails the {label} tests\n{run.output_tail}"
                )
        self.expected_hidden = sorted(reference.outcomes)
        self.expected_visible = sorted(visible.outcomes)

    def _run(self, solution: Path, tests: Path):
        with sandbox(solution, self.name, tests) as root:
            return run_pytest(root, self.timeout)

    def grade(self, submission: Path, agent: str) -> GradeResult:
        solution = submission / self.name
        tests = self._hidden_outcomes(solution)
        review = self._load_review(submission)
        scores = []
        for criterion in self.task.rubric.criteria:
            match criterion.grader:
                case Grader.HIDDEN_TESTS:
                    fraction, evidence = self._score_tests(criterion, tests)
                case Grader.MUTATION:
                    fraction, evidence = self._score_mutation(submission / "tests")
                case Grader.STATIC:
                    fraction, evidence = self._score_static(submission, tests)
                case Grader.MANUAL:
                    fraction, evidence = self._score_manual(criterion, submission, review)
            scores.append(
                CriterionScore(
                    id=criterion.id,
                    name=criterion.name,
                    weight=criterion.weight,
                    fraction=fraction,
                    evidence=evidence,
                )
            )
        return GradeResult(
            task_id=self.task.id,
            agent=agent,
            task_fingerprint=self.task.fingerprint(),
            resolved=all(outcome == "passed" for outcome in tests.values()),
            criteria=scores,
            tests=tests,
            reviewer=review.reviewer if review else None,
            review_notes=review.notes if review else "",
        )

    # -- behaviour ---------------------------------------------------------------------------

    def _hidden_outcomes(self, solution: Path) -> dict[str, str]:
        expected = [(n, _suite_of(n)) for n in self.expected_hidden]
        expected_visible = [(n, "visible") for n in self.expected_visible]
        if not solution.is_file():
            hidden = visible = {}
        else:
            hidden = self._run(solution, self.task.hidden_tests).outcomes
            # The original visible tests, not the submission's edited copy of them.
            visible = self._run(solution, self.task.visible_tests).outcomes
        results = {}
        for names, outcomes in ((expected, hidden), (expected_visible, visible)):
            for nodeid, suite in names:
                outcome = outcomes.get(nodeid, "missing")
                if outcome not in ("passed", "missing"):
                    outcome = "failed"
                results[f"{suite}::{nodeid.split('::', 1)[1]}"] = outcome
        return results

    def _score_tests(self, criterion: Criterion, tests: dict[str, str]):
        mine = {n: o for n, o in tests.items() if n.split("::", 1)[0] in criterion.suites}
        if not mine:
            raise BenchmarkError(f"{self.task.id}: no tests found for {criterion.id!r}")
        passed = sum(outcome == "passed" for outcome in mine.values())
        evidence = [f"{passed}/{len(mine)} tests passed"]
        evidence += [f"{outcome}: {name}" for name, outcome in mine.items() if outcome != "passed"]
        return passed / len(mine), evidence

    # -- quality of the submission's own tests -------------------------------------------------

    def _score_mutation(self, tests: Path):
        """Share of known-wrong solutions that the submission's tests reject."""
        if not tests.is_dir():
            return 0.0, ["no tests/ directory"]
        on_reference = self._run(self.task.reference / self.name, tests)
        valid = on_reference.passed()
        evidence = []
        rejected = sorted(set(on_reference.outcomes) - valid)
        if rejected:
            evidence.append(
                f"{len(rejected)} test(s) fail on the reference solution and were not counted: "
                + ", ".join(rejected)
            )
        if not valid:
            return 0.0, [*evidence, "no usable tests"]

        reference = (self.task.reference / self.name).read_text()
        wrong = {"original_bug": (self.task.starter / self.name).read_text()}
        wrong |= {m.id: apply_mutant(reference, m) for m in self.task.rubric.mutants}
        survivors = []
        for mutant_id, source in wrong.items():
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / self.name
                path.write_text(source)
                if valid <= self._run(path, tests).passed():
                    survivors.append(mutant_id)
        killed = len(wrong) - len(survivors)
        evidence.insert(0, f"{killed}/{len(wrong)} wrong solutions caught")
        if survivors:
            evidence.append("not caught: " + ", ".join(survivors))
        return killed / len(wrong), evidence

    # -- maintainability -----------------------------------------------------------------------

    def _score_static(self, submission: Path, tests: dict[str, str]):
        """Clean code earns nothing unless it is a working change to the starter."""
        solution = submission / self.name
        if (
            not solution.is_file()
            or solution.read_text() == (self.task.starter / self.name).read_text()
        ):
            return 0.0, ["solution file is missing or unchanged"]
        if "passed" not in tests.values():
            return 0.0, ["the solution passes no tests"]
        checks = [
            self._check_lint(submission / self.name),
            self._check_diff_size(submission / self.name),
            self._check_scope(submission),
        ]
        evidence = [f"{'ok' if ok else 'FAILED'}: {text}" for ok, text in checks]
        return sum(ok for ok, _ in checks) / len(checks), evidence

    def _check_lint(self, solution: Path) -> tuple[bool, str]:
        limit = self.task.rubric.max_complexity
        label = f"ruff {RUFF_RULES}, complexity at most {limit}"
        process = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache"]
            + ["--select", RUFF_RULES, "--line-length", "100", "--output-format", "json"]
            + ["--config", f"lint.mccabe.max-complexity={limit}", str(solution)],
            capture_output=True,
            text=True,
        )
        if process.returncode not in (0, 1):
            raise BenchmarkError(f"ruff did not run: {process.stderr}")
        found = [f"{d['code']} line {d['location']['row']}" for d in json.loads(process.stdout)]
        return not found, label + (f" ({', '.join(found)})" if found else "")

    def _check_diff_size(self, solution: Path) -> tuple[bool, str]:
        limit = self.task.rubric.max_changed_lines
        changed = changed_lines((self.task.starter / self.name).read_text(), solution.read_text())
        return changed <= limit, f"{changed} changed lines, limit {limit}"

    def _check_scope(self, submission: Path) -> tuple[bool, str]:
        allowed = {self.name, EXPLANATION, "BRIEF.md", REVIEW_FILE}
        allowed |= {p.name for p in self.task.starter.iterdir()}
        extra = sorted(
            p.name
            for p in submission.iterdir()
            if p.name not in allowed and p.name != "tests" and p.name != "__pycache__"
        )
        return not extra, "no files outside the brief" + (f" (found {extra})" if extra else "")

    # -- human review --------------------------------------------------------------------------

    def _load_review(self, submission: Path) -> Review | None:
        path = submission / REVIEW_FILE
        return Review.model_validate(yaml.safe_load(path.read_text())) if path.exists() else None

    def _score_manual(self, criterion: Criterion, submission: Path, review: Review | None):
        explanation = submission / EXPLANATION
        if not explanation.is_file() or not explanation.read_text().strip():
            return 0.0, [f"no {EXPLANATION}"]
        if review is None or criterion.id not in review.answers:
            return None, ["waiting for review"]
        answers = review.answers[criterion.id]
        if len(answers) != len(criterion.checklist):
            raise ValueError(
                f"review of {submission} needs {len(criterion.checklist)} answers "
                f"for {criterion.id!r}, got {len(answers)}"
            )
        evidence = [
            f"{'yes' if a else 'no'}: {q}"
            for q, a in zip(criterion.checklist, answers, strict=True)
        ]
        return sum(answers) / len(answers), evidence


def changed_lines(before: str, after: str) -> int:
    """Removed plus added lines."""
    matcher = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    return sum(
        (old_end - old_start) + (new_end - new_start)
        for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes()
        if tag != "equal"
    )
