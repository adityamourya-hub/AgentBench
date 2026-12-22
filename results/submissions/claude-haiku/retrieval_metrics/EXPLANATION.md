# Explanation: incorrect Recall@K for missing targets

## Root cause
`rank_of` returns `len(candidates) + 1` for a missing target, so that the dashboard can plot it past the end of the list. The metrics reused that value as if it were a real rank. A missing target therefore got rank `len + 1`, and `recall_at_k` counted it as a hit whenever `k >= len + 1`. Recall@50 on a short candidate list was close to 1.0 for this reason. `reciprocal_rank` and `evaluate_run` (MRR) gave missing targets a small positive score for the same reason.

## Reproduce
```python
from retrieval_metrics import recall_at_k
recall_at_k("missing", ["a", "b"], 50)  # returned 1 before the fix; should be 0
```

## Change
- Added a private `_find_rank` that returns `None` when the target is absent.
- `recall_at_k`, `reciprocal_rank` and `evaluate_run` use `_find_rank`, so a missing target contributes 0.
- `rank_of` keeps its previous return value, including the `len + 1` placeholder for missing targets.
- Added `tests/test_missing_targets.py`.
- Public names, signatures, return types and raised errors are unchanged.

## Trade-off
`rank_of` and the metrics now disagree on missing targets by design. Callers that use `rank_of` to compute a metric must switch to the metric functions.
