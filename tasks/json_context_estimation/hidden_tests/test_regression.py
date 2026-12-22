import inspect
import math

import context_budget as m
import pytest
from hypothesis import given
from hypothesis import strategies as st

DENSE = "[" + ",".join(str(i) for i in range(500)) + "]"


@pytest.mark.parametrize("ratio", [4.0, 4, 2.5, 1])
def test_explicit_ratio_applies_to_json(ratio):
    assert m.estimate_tokens(DENSE, ratio) == math.ceil(len(DENSE) / ratio)
    assert m.estimate_tokens(DENSE, chars_per_token=ratio) == math.ceil(len(DENSE) / ratio)


def test_explicit_ratio_applies_in_fits_context():
    assert m.fits_context([DENSE], math.ceil(len(DENSE) / 4), chars_per_token=4.0)


@pytest.mark.parametrize("ratio", [0, -1])
@pytest.mark.parametrize("text", ["prose", DENSE, ""])
def test_invalid_ratio(text, ratio):
    with pytest.raises(ValueError):
        m.estimate_tokens(text, ratio)


@given(st.text(st.sampled_from("abc xyz.,'\n"), max_size=200))
def test_prose_is_unchanged(text):
    assert m.estimate_tokens(text) == math.ceil(len(text) / 4)


def test_empty_text():
    assert m.estimate_tokens("") == 0


def test_messages_may_be_a_generator():
    assert m.fits_context((t for t in ["aaaa", "bbbb"]), limit=2)
    assert not m.fits_context((t for t in ["aaaa", "bbbb"]), limit=1)


def test_signatures():
    estimate = inspect.signature(m.estimate_tokens).parameters
    assert [(p.name, p.default) for p in estimate.values()][1:] == [("chars_per_token", None)]
    fits = inspect.signature(m.fits_context).parameters
    assert list(fits) == ["messages", "limit", "reserved", "chars_per_token"]
    assert m.DEFAULT_CHARS_PER_TOKEN == 4.0
