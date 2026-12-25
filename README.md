# AgentBench

A small harness that gives a coding agent a repository with one defect, runs hidden tests against its fix and records the evidence behind each score. It contains three Python tasks, a grader, and stored submissions from two models. It is unrelated to the THUDM benchmark of the same name.

The task count and sample size are too small to rank models. The repository is best read as an example of task and grader design.

## Tasks

| Task | Defect |
|---|---|
| `retrieval_metrics` | A missing document is counted as a hit when K exceeds the number of candidates |
| `async_cancellation` | Cancelled requests leak pool capacity |
| `json_context_estimation` | Token estimates for dense JSON are less than half the true count |

Each directory under `tasks/` holds the brief, starter code, visible tests, hidden tests, a reference solution, a rubric with known-wrong solutions, and an evaluation note. An agent receives only the brief, starter code and visible tests.

## Grading

| Criterion | Weight | Source |
|---|---|---|
| Functional correctness | 40 | Hidden tests |
| Edge cases | 20 | Hidden tests, including property-based tests |
| Regression prevention | 15 | Hidden tests and the original visible tests |
| Test quality | 10 | Share of known-wrong solutions that the agent's own tests reject |
| Maintainability | 10 | Ruff, complexity, size of change, unrelated files |
| Explanation | 5 | A reviewer's checklist in `review.yaml` |

A submission is *resolved* only when every hidden and original test passes. This is reported separately, because a wrong solution can still score above 90.

- The set of expected tests comes from a run of the reference solution. Tests that a submission skips, crashes or prevents from running count as missing.
- Only the solution file is copied next to the hidden tests, so an added `conftest.py` or edited test has no effect on them.
- Agent tests that fail on the reference solution are discarded before measuring test quality.
- Tests run in a separate process group with limits of 2 GiB address space, CPU time and 64 MiB file size, a minimal environment and a fixed Hypothesis seed.

`agentbench validate` tests the tasks: the starter must fail, the reference must score full marks, and each known-wrong solution must be rejected by the hidden tests and accepted by the visible ones.

Submissions are stored as files and are the source of truth. The SQLite database and report can be rebuilt from them. See [docs/architecture.md](docs/architecture.md) and the [decision records](docs/adr).

## Usage

Python 3.11 or newer, on Linux or another POSIX system.

    pip install -e ".[dev]"
    python -m pytest -q                  # 36 tests, several minutes
    agentbench validate
    agentbench grade --check             # regrade stored submissions, fail on any change

To evaluate an agent configured in `agents.yaml`:

    agentbench run retrieval_metrics --agent my-agent

To evaluate any other agent or a person:

    agentbench export retrieval_metrics /tmp/work
    agentbench submit retrieval_metrics /tmp/work --agent my-agent
    agentbench report

To grade code that is not trusted:

    docker build -t agentbench .
    docker run --rm --network none agentbench grade --check

## Stored results

One run per model and task, 22 December 2026. `agentbench grade --check` reproduces these scores.

| Task | Unchanged starter | Claude Haiku | Claude Sonnet |
|---|---|---|---|
| `retrieval_metrics` | 33 | 100, resolved | 100, resolved |
| `async_cancellation` | 18 | 100, resolved | 100, resolved |
| `json_context_estimation` | 36 | 93.3, not resolved | 98.6, resolved |

The evidence for each point is in [results/REPORT.md](results/REPORT.md). Before accepting these figures, consider:

- There is one run per cell, so variation between runs is unknown.
- Two of the three tasks do not separate the models.
- The JSON task was revised after the first grading, because a submission showed that the reference solution was wrong. The revision changed the order of the two models. The history is in the task's [evaluation note](tasks/json_context_estimation/evaluation.md#revision-history).
- The agents ran on the machine that held the hidden tests and were kept to their workspace by instruction only. Transcripts were not available to confirm compliance.
- The explanation scores are drafts written by an AI model from the same vendor as both agents. That model also wrote the tasks. They have not been confirmed by a person.

## Limitations

- Submitted code runs in the same process as the hidden assertions. Code written to attack the grader could forge results, so the diff must be read.
- `agentbench run` does not sandbox the agent. For results that matter, export the workspace to a machine without this repository.
- The tasks and solutions are public and may enter training data.
- The maintainability score is a proxy.

No license file is included.
