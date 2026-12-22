import pytest
from retrieval_metrics import evaluate_run, recall_at_k, reciprocal_rank

DOCS = [f"d{i}" for i in range(1, 23)]  # 22 candidates


def test_found_inside_cutoff():
    assert recall_at_k("d3", DOCS, 5) == 1


def test_found_outside_cutoff():
    assert recall_at_k("d8", DOCS, 5) == 0


@pytest.mark.parametrize("k", [23, 50, 100])
def test_missing_is_never_a_hit(k):
    assert recall_at_k("absent", DOCS, k) == 0


def test_missing_has_zero_reciprocal_rank():
    assert reciprocal_rank("absent", DOCS) == 0


def test_run_recall_ignores_missing_targets():
    report = evaluate_run([("d1", DOCS), ("absent", DOCS)], ks=(50,))
    assert report["recall@50"] == 0.5


def test_run_mrr_ignores_missing_targets():
    report = evaluate_run([("d2", DOCS), ("absent", DOCS)], ks=(50,))
    assert report["mrr"] == pytest.approx(0.25)
