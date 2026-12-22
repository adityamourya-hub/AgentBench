import json
from pathlib import Path

import pytest
from context_budget import estimate_tokens, fits_context

SAMPLES = json.loads(Path(__file__).with_name("hidden_samples.json").read_text())


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["name"] for s in SAMPLES])
def test_accuracy(sample):
    ratio = estimate_tokens(sample["text"]) / sample["tokens"]
    assert 0.9 <= ratio <= 1.3


def test_fits_context_rejects_dense_json_that_is_too_long():
    dense = next(s for s in SAMPLES if s["name"] == "floats")
    assert not fits_context([dense["text"]], limit=int(dense["tokens"] * 0.85))


def test_fits_context_accepts_json_with_room_to_spare():
    dense = next(s for s in SAMPLES if s["name"] == "floats")
    assert fits_context([dense["text"]], limit=int(dense["tokens"] * 1.35))
