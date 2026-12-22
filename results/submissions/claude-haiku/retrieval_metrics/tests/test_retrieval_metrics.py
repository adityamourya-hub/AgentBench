import pytest
from retrieval_metrics import evaluate_run, rank_of, recall_at_k, reciprocal_rank

DOCS = [f"d{i}" for i in range(1, 11)]


def test_rank_is_one_based():
    assert rank_of("d3", DOCS) == 3


def test_recall_when_target_is_retrieved():
    assert recall_at_k("d3", DOCS, 5) == 1
    assert recall_at_k("d8", DOCS, 5) == 0


def test_reciprocal_rank():
    assert reciprocal_rank("d4", DOCS) == 0.25


def test_evaluate_run():
    report = evaluate_run([("d1", DOCS), ("d8", DOCS)], ks=(3, 5))
    assert report == {"recall@3": 0.5, "recall@5": 0.5, "mrr": pytest.approx(0.5625)}
