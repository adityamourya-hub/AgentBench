# Architecture

## Requirements

- **Trustworthy:** every point has evidence, and a broken task or environment stops grading instead of producing a score.
- **Reproducible:** the same submission always gets the same score.
- **Safe enough:** a submission may hang, crash or try to game the tests.
- **Small:** one person can run it on a laptop. Expected load is tens of runs, not thousands.

## Data flow

```
tasks/<id>/ ──export──▶ workspace ──agent──▶ finished workspace
    │                   (brief, starter,           │
    │                    visible tests)          submit
    │                                              ▼
    │                              results/submissions/<agent>/<task>/
    │                                              │
    └──hidden tests, reference, wrong solutions──▶ grader ──▶ results.sqlite ──▶ REPORT.md
                                                   ▲
                                       review.yaml ┘
```

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic models for rubrics, reviews and results |
| `runner.py` | Workspaces, agent processes, pytest sandboxes |
| `grader.py` | Scores one submission |
| `validate.py` | Checks that a task can tell right from wrong |
| `store.py` | SQLite: `runs`, `criterion_scores`, `test_outcomes` |
| `report.py`, `cli.py` | Markdown output and commands |

Submissions are the source of truth. The database can be rebuilt from them with `agentbench grade`.

## How grading resists bad submissions

| Problem | Handling |
|---|---|
| Edits or deletes the visible tests | The original copies are run |
| Exits, crashes or skips so that tests disappear | The reference run defines the list of tests. Absent ones count as missing |
| Hangs | Time, CPU and memory limits. The whole process group is killed, and results logged before the hang are kept |
| Adds a `conftest.py` | Only the solution file is copied next to the hidden tests |
| Writes tests that always fail | Tests that fail on the reference are not counted |
| Reads secrets | Tests run with a minimal environment |

## Known limits

- **Submitted code shares a process with the hidden tests.** Code written to attack the grader could forge outcomes. Reading the diff is still necessary.
- **Agents are not sandboxed by `agentbench run`.** An agent on the same machine could read `tasks/`. For results that matter, export the workspace and run the agent in a container or machine without this repository.
- **Published tasks can leak into training data.** Keep some tasks private if long-term comparisons matter.
- **Maintainability is a proxy.** Lint and change size do not measure readability.

## What to revisit with growth

- Repeat each run several times and report the spread.
- Grade in parallel. Grading one submission starts about ten pytest processes, one after another.
- Run submitted code in a separate process from the assertions.

## Decisions

- [ADR-1: Store submissions as files and results in SQLite](adr/0001-storage.md)
- [ADR-2: Score agent-written tests with known-wrong solutions](adr/0002-test-quality.md)
