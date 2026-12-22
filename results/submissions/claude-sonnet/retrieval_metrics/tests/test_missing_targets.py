import pytest
from hypothesis import given
from hypothesis import strategies as st

from retrieval_metrics import evaluate_run, rank_of, recall_at_k, reciprocal_rank

DOCS = [f"d{i}" for i in range(1, 11)]


@pytest.mark.parametrize(
    "target, candidates, k, expected",
    [
        ("d3", DOCS, 5, 1),
        ("d8", DOCS, 5, 0),
        ("missing", DOCS, 100, 0),
        ("missing", DOCS, len(DOCS) + 1, 0),
        ("d1", [], 1, 0),
        ("d5", DOCS, 5, 1),
    ],
)
def test_recall_scenarios(target, candidates, k, expected):
    assert recall_at_k(target, candidates, k) == expected


@pytest.mark.parametrize("candidates", [[], DOCS])
def test_missing_target_scores_zero_everywhere(candidates):
    assert reciprocal_rank("missing", candidates) == 0.0
    report = evaluate_run([("missing", candidates)], ks=(1, 100))
    assert report == {"recall@1": 0.0, "recall@100": 0.0, "mrr": 0.0}


def test_rank_of_still_places_missing_target_past_the_end():
    assert rank_of("missing", DOCS) == len(DOCS) + 1
    assert rank_of("missing", []) == 1


def test_first_duplicate_counts():
    docs = ["a", "b", "a", "b"]
    assert rank_of("b", docs) == 2
    assert reciprocal_rank("b", docs) == 0.5
    assert recall_at_k("b", docs, 1) == 0


ids = st.sampled_from("abcdef")


@given(ids, st.lists(ids, max_size=10), st.integers(min_value=1, max_value=50))
def test_metrics_match_definition(target, candidates, k):
    found = target in candidates
    rank = candidates.index(target) + 1 if found else None
    recall = int(found and rank <= k)
    rr = 1 / rank if found else 0.0
    assert recall_at_k(target, candidates, k) == recall
    assert reciprocal_rank(target, candidates) == rr
    assert evaluate_run([(target, candidates)], ks=[k]) == {f"recall@{k}": recall, "mrr": rr}
