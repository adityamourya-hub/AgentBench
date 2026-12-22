# ADR-1: Store submissions as files and results in SQLite

**Status:** Accepted
**Date:** 2026-12-22

## Context

Results must be queryable and must be checkable by someone who only has the repository. Rubrics and tests will change, so old scores need to be recomputed.

## Options

| | Files and SQLite | Database only | JSON files only |
|---|---|---|---|
| Grade again after a rubric change | Yes | Only if code is stored as blobs | Yes |
| Review a submission in a pull request | Yes | No | Yes |
| Query across runs | Yes | Yes | Needs custom code |
| Moving parts | Two | One | One |

## Decision

Keep each finished workspace as plain files, and store grades in SQLite. Each grade carries a hash of the task, so the report can mark grades from an older version.

## Consequences

- `agentbench grade --check` runs in CI and fails if a published score no longer holds.
- The committed database is a binary file, so its changes cannot be read in a diff. `REPORT.md` covers that need.
- SQLite allows one writer at a time. Parallel grading would need a single process to save results.
