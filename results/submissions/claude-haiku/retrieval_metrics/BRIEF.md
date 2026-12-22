# Fix incorrect Recall@K

`retrieval_metrics.py` scores a retrieval system in which every query has exactly one correct document.

## The problem

Missing documents are counted as successful matches when K is larger than the number of candidates that were returned.
On a corpus slice where some queries return only a few candidates, Recall@50 came out close to 1.0 even though many targets were never retrieved.

## What to do

Fix the metrics so that a target that was not retrieved contributes 0 to every metric in the module, for any K.

| Scenario | Recall@K |
|---|---|
| Target at rank 3, K=5 | 1 |
| Target at rank 8, K=5 | 0 |
| Target missing, K=100 | 0 |
| Empty candidate list | 0 |
| Target at exactly rank K | 1 |

## Constraints

- Keep the public API: function names, parameters, return types and raised errors.
- `rank_of` is also used by a dashboard that plots missing targets one place past the end of the list. Its return value must not change, including for missing targets.
- If a document appears more than once, its first position counts.

## Deliverables

- Change only `retrieval_metrics.py`, and add tests under `tests/`.
- Write `EXPLANATION.md` (at most 200 words): the root cause, how to reproduce it, what you changed and any trade-off.

Python standard library only. `pytest` and `hypothesis` are available for tests.
