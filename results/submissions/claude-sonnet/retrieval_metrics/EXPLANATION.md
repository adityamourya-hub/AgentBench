# Missing targets counted as hits

## Root cause
`rank_of` returns `len(candidates) + 1` for a missing target, which the dashboard needs. The metrics treated that placeholder as a real rank, so it passed `rank <= k` whenever `k > len(candidates)`. It also gave missing targets a reciprocal rank of `1 / (len + 1)`, inflating MRR. An empty list scored 1.

## Reproduce
```python
recall_at_k("x", ["a"], 5)   # was 1, now 0
reciprocal_rank("x", [])     # was 1.0, now 0.0
```

## Change
A private `_retrieved_rank` returns `None` when the rank is past the end. `recall_at_k`, `reciprocal_rank` and `evaluate_run` use it and score `None` as 0. `rank_of` and the public API are unchanged. Tests are in `tests/test_missing_targets.py`.

## Trade-off
The helper relies on `rank_of`'s past-the-end convention, which keeps one search implementation and first-occurrence behaviour. If that convention changes, the helper must change too.

Previously reported Recall@K and MRR may be too high and should be recomputed where targets were missing.
