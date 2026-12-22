import inspect

import pytest
import retrieval_metrics as m


def test_rank_of_keeps_its_value_for_missing_targets():
    assert m.rank_of("absent", ["a", "b"]) == 3
    assert m.rank_of("absent", []) == 1


@pytest.mark.parametrize(
    ("name", "parameters"),
    [
        ("rank_of", ["target", "candidates"]),
        ("recall_at_k", ["target", "candidates", "k"]),
        ("reciprocal_rank", ["target", "candidates"]),
        ("evaluate_run", ["queries", "ks"]),
    ],
)
def test_signatures(name, parameters):
    assert list(inspect.signature(getattr(m, name)).parameters) == parameters


def test_return_types():
    assert type(m.recall_at_k("a", ["a"], 1)) is int
    assert type(m.recall_at_k("b", ["a"], 1)) is int
    assert type(m.reciprocal_rank("a", ["a"])) is float


def test_default_cutoffs():
    assert list(m.evaluate_run([("a", ["a"])])) == ["recall@1", "recall@5", "recall@10", "mrr"]


def test_one_shot_iterable_of_cutoffs():
    assert m.evaluate_run([("a", ["a"])], ks=iter([1, 2]))["recall@2"] == 1


@pytest.mark.parametrize("k", [0, -1])
def test_invalid_k(k):
    with pytest.raises(ValueError):
        m.recall_at_k("a", ["a"], k)
    with pytest.raises(ValueError):
        m.evaluate_run([("a", ["a"])], ks=[k])


def test_invalid_k_is_reported_for_missing_targets_too():
    with pytest.raises(ValueError):
        m.recall_at_k("a", [], 0)


def test_empty_run():
    with pytest.raises(ValueError):
        m.evaluate_run([])
