import pytest
from hypothesis import given
from hypothesis import strategies as st
from retrieval_metrics import evaluate_run, recall_at_k, reciprocal_rank

ids = st.sampled_from("abcdefgh")
candidate_lists = st.lists(ids, max_size=12)
cutoffs = st.integers(1, 30)


@pytest.mark.parametrize("k", [1, 5, 100])
def test_empty_candidates(k):
    assert recall_at_k("a", [], k) == 0
    assert reciprocal_rank("a", []) == 0


def test_run_of_only_empty_candidates():
    assert evaluate_run([("a", []), ("b", [])], ks=(1, 10)) == {
        "recall@1": 0,
        "recall@10": 0,
        "mrr": 0,
    }


@pytest.mark.parametrize("k", [1, 2, 3])
def test_target_at_exactly_k(k):
    assert recall_at_k(f"d{k}", ["d1", "d2", "d3"], k) == 1


def test_first_duplicate_counts():
    docs = ["x", "a", "y", "a"]
    assert recall_at_k("a", docs, 2) == 1
    assert reciprocal_rank("a", docs) == 0.5


@given(ids, candidate_lists, cutoffs)
def test_recall_is_membership_in_the_first_k(target, candidates, k):
    assert recall_at_k(target, candidates, k) == int(target in candidates[:k])


@given(st.lists(st.tuples(ids, candidate_lists), min_size=1, max_size=8), cutoffs)
def test_run_is_the_mean_of_single_query_scores(queries, k):
    report = evaluate_run(queries, ks=[k])
    recall = sum(t in c[:k] for t, c in queries) / len(queries)
    mrr = sum(1 / (c.index(t) + 1) if t in c else 0 for t, c in queries) / len(queries)
    assert report[f"recall@{k}"] == pytest.approx(recall)
    assert report["mrr"] == pytest.approx(mrr)
