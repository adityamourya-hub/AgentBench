import pytest
from context_budget import estimate_tokens, fits_context


def test_prose_uses_four_characters_per_token():
    assert estimate_tokens("hello world!") == 3


def test_fits_context():
    assert fits_context(["a" * 40], limit=10)
    assert not fits_context(["a" * 40], limit=10, reserved=1)


def test_ratio_must_be_positive():
    with pytest.raises(ValueError):
        estimate_tokens("abc", chars_per_token=0)
