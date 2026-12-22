# AgentBench

A small, reproducible benchmark that asks coding agents to fix real kinds of engineering bugs, and shows the evidence behind every score.

| Task | Problem | What it tests |
|---|---|---|
| [`retrieval_metrics`](tasks/retrieval_metrics/brief.md) | Missing documents count as hits when K exceeds the candidate count | Finding every copy of a defect without breaking a caller |
| [`async_cancellation`](tasks/async_cancellation/brief.md) | Cancelled requests leak pool capacity | Cleanup on every exit path |
| [`json_context_estimation`](tasks/json_context_estimation/brief.md) | Token estimates for dense JSON are less than half the real count | Generalising beyond the samples, with exact backward compatibility |

## Results

One run per agent and task, 22 December 2026. The [full report](results/REPORT.md) lists the evidence for every point.

| Task | Unchanged starter | Claude Haiku | Claude Sonnet |
|---|---|---|---|
| `retrieval_metrics` | 33 | 100, resolved | 100, resolved |
| `async_cancellation` | 18 | 100, resolved | 100, resolved |
| `json_context_estimation` | 36 | 93.3, **not resolved** | 98.6, resolved |

**The JSON task was corrected after the first grading, and that changed the ranking.** Version 1 gave Haiku 95.0 of 95 and Sonnet 93.6 of 95, before the explanations were reviewed. Reading the submissions showed that Sonnet's tests were right and the reference solution was wrong. The [revision history](tasks/json_context_estimation/evaluation.md#revision-history) has the details. All three of Haiku's failures come from samples added in version 2. The brief that both agents worked from did not change.

### Example finding

> Haiku's estimator passes on common JSON but reports about half the real token count for base64 strings. It assumes that long runs of letters are words. Sonnet's solution detects unlikely letter patterns and stays within the target band on all 19 hidden samples. I prefer Sonnet's solution because undercounting is the failure the brief set out to fix, although its heuristics are harder to maintain.

### What these results do not show

- **One run each.** This is not enough to rank the models. Agents vary between runs.
- **Two tasks are too easy to separate these agents.** Both agents got full marks.
- **Isolation was by instruction.** The agents ran as Claude Code subagents on the machine that held the hidden tests. They were told to stay in their workspace, but their transcripts were not available to confirm it.
- **The explanation scores are drafts.** An AI model reviewed them. It also wrote the tasks, and it comes from the same company as both agents.

## Quick start

```bash
pip install -e .
agentbench validate                  # check that the tasks are sound
agentbench grade --check             # reproduce the published scores
```

Evaluate an agent:

```bash
# A command-line agent configured in agents.yaml
agentbench run retrieval_metrics --agent my-agent

# Any other agent, or a person
agentbench export retrieval_metrics /tmp/work
agentbench submit retrieval_metrics /tmp/work --agent my-agent

agentbench report                    # rewrite results/REPORT.md
```

To grade code that you do not trust, use the container without a network:

```bash
docker build -t agentbench .
docker run --rm --network none agentbench grade --check
```

## How scoring works

| Criterion | Weight | How it is measured |
|---|---|---|
| Functional correctness | 40 | Hidden tests |
| Edge-case handling | 20 | Hidden tests, including property-based tests |
| Regression prevention | 15 | Hidden compatibility tests and the original visible tests |
| Test quality | 10 | Share of known-wrong solutions that the agent's own tests catch |
| Maintainability | 10 | Lint and complexity, size of the change, no unrelated files |
| Written explanation | 5 | A reviewer's yes/no checklist, stored in `review.yaml` |

*Resolved* is reported next to the score and means that every behavioural test passes. A solution can score 93 and still be wrong.

`agentbench validate` tests the benchmark itself. For each task, the starter must fail, the reference must earn full marks, and every known-wrong solution must be rejected by the hidden tests and missed by the visible ones.

## Add a task

Copy the layout of an existing task, then run `agentbench validate`:

```
tasks/<id>/
├── brief.md              what the agent sees
├── starter/              code with the bug
├── tests/                visible tests, which pass on the starter
├── reference_solution/
├── hidden_tests/         test_functional.py, test_edge.py, test_regression.py
├── rubric.yaml           weights, limits, checklist and wrong solutions
└── evaluation.md         root cause and what separates good from weak answers
```

Candidates for the next tasks are INT4 weight packing, concurrent cache operations, structured message parsing, filesystem cleanup failures and Diffusers guidance tracking.

See [the architecture notes](docs/architecture.md) for the design and its limits.
