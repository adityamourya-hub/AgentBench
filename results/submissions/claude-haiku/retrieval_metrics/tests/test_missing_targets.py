import pytest

from retrieval_metrics import evaluate_run, rank_of, recall_at_k, reciprocal_rank

DOCS = [f"d{i}" for i in range(1, 11)]


def test_scenario_table():
    assert recall_at_k("d3", DOCS, 5) == 1
    assert recall_at_k("d8", DOCS, 5) == 0
    assert recall_at_k("zz", DOCS, 100) == 0
    assert recall_at_k("d1", [], 1) == 0
    assert recall_at_k("d5", DOCS, 5) == 1


def test_missing_target_is_zero_for_any_k():
    for k in (1, 10, 11, 50, 100, 10_000):
        assert recall_at_k("missing", DOCS, k) == 0


def test_missing_target_reciprocal_rank_is_zero():
    assert reciprocal_rank("missing", DOCS) == 0.0
    assert reciprocal_rank("missing", []) == 0.0


def test_empty_candidates_contribute_zero():
    assert recall_at_k("d1", [], 50) == 0
    assert reciprocal_rank("d1", []) == 0.0


def test_rank_of_missing_is_unchanged_for_dashboard():
    assert rank_of("missing", DOCS) == len(DOCS) + 1
    assert rank_of("missing", []) == 1


def test_first_occurrence_counts():
    docs = ["a", "b", "a", "c"]
    assert rank_of("a", docs) == 1
    assert recall_at_k("a", docs, 1) == 1
    assert reciprocal_rank("a", docs) == 1.0


def test_evaluate_run_ignores_missing_targets_for_large_k():
    queries = [("d1", DOCS), ("missing", DOCS[:2])]
    report = evaluate_run(queries, ks=(50,))
    assert report["recall@50"] == pytest.approx(0.5)
    assert report["mrr"] == pytest.approx(0.5)


def test_evaluate_run_all_missing_is_zero():
    report = evaluate_run([("x", ["a"]), ("y", [])], ks=(50,))
    assert report == {"recall@50": 0.0, "mrr": 0.0}


def test_invalid_k_still_raises():
    with pytest.raises(ValueError):
        recall_at_k("d1", DOCS, 0)
    with pytest.raises(ValueError):
        evaluate_run([("d1", DOCS)], ks=(0,))
    with pytest.raises(ValueError):
        evaluate_run([])
