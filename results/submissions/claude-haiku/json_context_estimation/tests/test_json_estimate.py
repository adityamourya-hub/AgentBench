import json
import math
import sys
import time
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from context_budget import estimate_tokens, fits_context  # noqa: E402

SAMPLES = json.loads((Path(__file__).parent / "json_samples.json").read_text())


def flat(text):
    return math.ceil(len(text) / 4.0)


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["name"] for s in SAMPLES])
def test_samples_within_bounds(sample):
    assert sample["tokens"] >= 100
    estimate = estimate_tokens(sample["text"])
    assert 0.9 * sample["tokens"] <= estimate <= 1.3 * sample["tokens"]


def test_dense_json_is_not_undercounted_by_flat_ratio():
    text = json.dumps(list(range(100000, 101000)), separators=(",", ":"))
    assert estimate_tokens(text) > 1.5 * flat(text)


def test_indented_and_compact_json_are_both_estimated():
    data = {"rows": [{"id": i, "score": i / 7, "tag": "abc"} for i in range(50)]}
    compact = json.dumps(data, separators=(",", ":"))
    indented = json.dumps(data, indent=4)
    for text in (compact, indented):
        estimate = estimate_tokens(text)
        assert estimate > flat(text)
    assert estimate_tokens(indented) > estimate_tokens(compact)


def test_surrounding_whitespace_is_allowed():
    body = json.dumps(list(range(300)))
    padded = estimate_tokens("  \n" + body + "\n ")
    assert abs(padded - estimate_tokens(body)) <= 2
    assert padded > 0


@pytest.mark.parametrize(
    "text",
    [
        "hello world, this is prose that is not JSON at all.",
        "42",
        "[note] call back",
        "[1, 2, 3",
        '{"a": 1',
        "",
        "   ",
        "true",
        '"quoted"',
    ],
)
def test_non_json_keeps_flat_ratio(text):
    assert estimate_tokens(text) == flat(text)


def test_explicit_ratio_wins_for_json():
    text = json.dumps(list(range(500)))
    assert estimate_tokens(text, chars_per_token=2.0) == math.ceil(len(text) / 2.0)
    assert estimate_tokens(text, chars_per_token=4.0) == flat(text)


def test_non_positive_ratio_still_raises_for_json():
    with pytest.raises(ValueError):
        estimate_tokens(json.dumps([1, 2]), chars_per_token=0)


def test_fits_context_uses_json_estimate():
    text = json.dumps(list(range(100000, 101000)), separators=(",", ":"))
    limit = flat(text) + 10
    assert not fits_context([text], limit=limit)
    assert fits_context([text], limit=estimate_tokens(text))


def test_deep_nesting_does_not_raise():
    text = "[" * 200000 + "]" * 200000
    assert estimate_tokens(text) > 0


def test_one_megabyte_document_is_fast():
    text = json.dumps([{"k": "v" * 10, "n": i} for i in range(40000)])
    assert len(text) > 900_000
    start = time.perf_counter()
    estimate_tokens(text)
    assert time.perf_counter() - start < 5


@settings(max_examples=300)
@given(st.text())
def test_never_raises_on_arbitrary_text(text):
    assert estimate_tokens(text) >= 0
    assert fits_context([text], limit=10**9)


@settings(max_examples=200)
@given(st.recursive(st.integers() | st.text() | st.booleans() | st.none(),
                    lambda c: st.lists(c) | st.dictionaries(st.text(), c), max_leaves=50))
def test_generated_json_estimates_are_positive(value):
    text = json.dumps(value)
    if isinstance(value, (list, dict)):
        assert estimate_tokens(text) >= 1
    assert estimate_tokens(text) >= 0
