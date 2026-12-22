import json
import math
import time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from context_budget import estimate_tokens, fits_context

SAMPLES = json.loads((Path(__file__).parent / "json_samples.json").read_text())


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s["name"])
def test_samples_within_bounds(sample):
    assert 0.9 <= estimate_tokens(sample["text"]) / sample["tokens"] <= 1.3


@pytest.mark.parametrize(
    "text",
    ["42", '"a b"', "null", "[note] call back", '{"a": [1, 2', "[NaN]", "\x0c[1]", ""],
)
def test_non_json_is_unchanged(text):
    assert estimate_tokens(text) == math.ceil(len(text) / 4)


@given(st.text())
def test_any_string(text):
    result = estimate_tokens(text)
    assert isinstance(result, int) and result >= 0
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        assert result == math.ceil(len(text) / 4)


@given(st.recursive(st.none() | st.integers() | st.text(), st.lists))
def test_explicit_ratio_wins(value):
    text = json.dumps([value])
    assert estimate_tokens(text, chars_per_token=4.0) == math.ceil(len(text) / 4)


def test_long_integer_is_still_json():
    assert estimate_tokens("[" + "1" * 6000 + "]") >= 2000


@pytest.mark.parametrize(
    "text",
    [
        "[" * 500_000 + "]" * 500_000,
        "[" + "1," * 500_000 + "1]",
        '["' + "x" * 1_000_000 + '"]',
    ],
    ids=["deep", "numbers", "string"],
)
def test_large_documents_are_fast(text):
    start = time.monotonic()
    estimate_tokens(text)
    assert time.monotonic() - start < 5


def test_fits_context_uses_json_estimate():
    text = json.dumps(list(range(100, 200)), separators=(",", ":"))
    assert not fits_context([text], limit=len(text) // 4)
