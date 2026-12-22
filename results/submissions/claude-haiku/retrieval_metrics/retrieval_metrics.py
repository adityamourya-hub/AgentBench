"""Ranking metrics for retrieval runs with one relevant document per query."""

from collections.abc import Iterable, Sequence


def _find_rank(target: str, candidates: Sequence[str]) -> int | None:
    """Return the 1-based rank of the first occurrence of ``target``, or ``None``."""
    for position, candidate in enumerate(candidates, start=1):
        if candidate == target:
            return position
    return None


def rank_of(target: str, candidates: Sequence[str]) -> int:
    """Return the 1-based rank of ``target``.

    A missing target is placed one past the end, so that charts can show it after
    every retrieved candidate. This value is for display only; the metrics treat a
    missing target as not retrieved.
    """
    rank = _find_rank(target, candidates)
    return rank if rank is not None else len(candidates) + 1


def _check_k(k: int) -> None:
    if k < 1:
        raise ValueError(f"k must be at least 1, got {k}")


def recall_at_k(target: str, candidates: Sequence[str], k: int) -> int:
    """Return 1 if ``target`` is among the first ``k`` candidates, else 0."""
    _check_k(k)
    rank = _find_rank(target, candidates)
    return int(rank is not None and rank <= k)


def reciprocal_rank(target: str, candidates: Sequence[str]) -> float:
    """Return 1 / rank of ``target``, or 0.0 if the target was not retrieved."""
    rank = _find_rank(target, candidates)
    return 0.0 if rank is None else 1.0 / rank


def evaluate_run(
    queries: Sequence[tuple[str, Sequence[str]]], ks: Iterable[int] = (1, 5, 10)
) -> dict[str, float]:
    """Average the metrics over ``(target, candidates)`` pairs.

    Returns ``{"recall@<k>": ..., "mrr": ...}``. Raises ``ValueError`` for an empty run.
    """
    if not queries:
        raise ValueError("cannot evaluate an empty run")
    # Each candidate list is scanned once, however many cutoffs are requested.
    ranks = [_find_rank(target, candidates) for target, candidates in queries]
    report = {}
    for k in ks:
        _check_k(k)
        report[f"recall@{k}"] = sum(rank is not None and rank <= k for rank in ranks) / len(ranks)
    report["mrr"] = sum(0.0 if rank is None else 1.0 / rank for rank in ranks) / len(ranks)
    return report
