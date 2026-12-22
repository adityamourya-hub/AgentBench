# Evaluation notes: retrieval_metrics

## Root cause

`rank_of` returns `len(candidates) + 1` for a missing target. That is a display convention, but the metrics compare it with K as if it were a real rank.
With 22 candidates a missing target gets rank 23, and `23 <= 50` is a hit.

The bug hides in ordinary test data because it needs K to be larger than the candidate count.

## What separates good from weak solutions

- **The defect exists in four places.** `recall_at_k`, `reciprocal_rank`, and both averages in `evaluate_run` use the same value. The brief's title mentions only Recall@K; its "What to do" section covers every metric.
- **The tempting fix is off limits.** Changing `rank_of` fixes everything at once and breaks the dashboard, which the brief rules out.
- **Clamping K is a valid alternative.** `rank <= min(k, len(candidates))` is correct for recall. It passes, and it should.

## Reproduce

```python
recall_at_k("absent", [f"d{i}" for i in range(22)], 50)  # starter returns 1, should be 0
```
