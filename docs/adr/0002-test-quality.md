# ADR-2: Score agent-written tests with known-wrong solutions

**Status:** Accepted
**Date:** 2026-12-22

## Context

Ten points go to the quality of the tests an agent writes. The measure should reward tests that would catch a bad fix, not tests that merely exist.

## Options

| | Line coverage | Model or human judgement | Known-wrong solutions |
|---|---|---|---|
| Measures bug detection | No | Indirectly | Yes |
| Repeatable | Yes | No | Yes |
| Work per task | None | Per submission | Six or seven wrong solutions |

## Decision

Each rubric lists plausible wrong fixes as text replacements on the reference solution. The score is the share that the agent's tests reject, with the original bug included. Tests that fail on the reference are left out first.

## Consequences

- Wrong solutions also test the benchmark: the hidden tests must reject all of them.
- Tests that import an agent's private helpers fail on the reference and earn nothing.
- A correct test can be left out if the reference is wrong. This happened in version 1 of the JSON task and is how its errors were found. The report therefore lists every test that was left out.
