import json
import time
from pathlib import Path

import pytest
from context_budget import estimate_tokens
from hypothesis import given
from hypothesis import strategies as st

SAMPLES = json.loads(Path(__file__).with_name("hidden_samples.json").read_text())


def legacy(text):
    return -(-len(text) // 4)


LOOKS_LIKE_JSON = [
    "[note] call the customer back before noon",
    "{name}, your order has shipped",
    '{"a": 1, "b": [1, 2, 3',
    '{"a": 1} trailing words',
    '{"a": 1}\n{"a": 2}\n{"a": 3}',
    "{'single': 'quotes', 'are': 'not json'}",
    "[1, 2, 3,]",
]


@pytest.mark.parametrize("text", LOOKS_LIKE_JSON)
def test_almost_json_is_unchanged(text):
    assert estimate_tokens(text) == legacy(text)


@pytest.mark.parametrize("text", ["42", "-1234567.5", "true", "null", '"a quoted string"'])
def test_scalars_are_unchanged(text):
    assert estimate_tokens(text) == legacy(text)


@pytest.mark.parametrize("name", ["floats", "records", "prose_values"])
def test_surrounding_whitespace_is_still_json(name):
    sample = next(s for s in SAMPLES if s["name"] == name)
    ratio = estimate_tokens(f"\n  {sample['text']}\n") / sample["tokens"]
    assert 0.9 <= ratio <= 1.3


@pytest.mark.parametrize(
    "text",
    ["[" * 200_000, "[" * 200_000 + "]" * 200_000, "[" + "9" * 10_000 + "]", "{}", "[]"],
    ids=["unclosed", "deeply_nested", "huge_integer", "empty_object", "empty_array"],
)
def test_hostile_input_does_not_raise(text):
    assert isinstance(estimate_tokens(text), int)


@given(st.text(st.characters(codec="utf-8"), max_size=60))
def test_any_text_is_safe_and_non_json_is_unchanged(text):
    result = estimate_tokens(text)
    try:
        container = isinstance(json.loads(text), (dict, list))
    except ValueError:
        container = False
    assert type(result) is int and result >= 0
    if not container:
        assert result == legacy(text)


@pytest.mark.parametrize(
    "value",
    [list(range(150_000)), ["a" * 1_000_000], ["a/" * 500_000]],
    ids=["numbers", "one_long_word", "many_short_pieces"],
)
def test_one_megabyte_is_quick(value):
    text = json.dumps(value)
    started = time.process_time()
    estimate_tokens(text)
    assert time.process_time() - started < 5
