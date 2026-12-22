"""Cheap token estimates for deciding whether messages fit in a context window."""

import json
import math
import re
from collections.abc import Iterable

DEFAULT_CHARS_PER_TOKEN = 4.0

# Pre-tokenizer classes for the JSON estimate. Digits, letters and punctuation are
# split into runs; each run type gets its own cost, because BPE tokenizers pack
# digits in groups of about three, words in pieces of a few letters, and
# punctuation in short merged groups such as ``"},``.
_DIGIT_RUN = re.compile(r"\d+")
_LETTER_RUN = re.compile(r"[^\W\d_]+")
_PUNCT_RUN = re.compile(r"[^\w\s]+")
_SPACE_RUN = re.compile(r"\s+")

_DIGITS_PER_TOKEN = 3
_LETTERS_PER_TOKEN = 8
_PUNCT_PER_TOKEN = 3
_SPACE_PER_TOKEN = 5


def _is_json_container(text: str) -> bool:
    """Return True if ``text`` is one JSON object or array (optional whitespace)."""
    stripped = text.strip(" \t\n\r")
    if stripped[:1] not in ("[", "{"):
        return False
    try:
        value = json.loads(stripped)
    except Exception:  # invalid JSON, too deep to parse, or an oversized int
        return False
    return isinstance(value, (list, dict))


def _estimate_json_tokens(text: str) -> int:
    """Estimate tokens for a JSON document from its character classes."""
    total = 0
    for run in _DIGIT_RUN.findall(text):
        total += -(-len(run) // _DIGITS_PER_TOKEN)
    for run in _LETTER_RUN.findall(text):
        total += -(-len(run) // _LETTERS_PER_TOKEN)
    for run in _PUNCT_RUN.findall(text):
        total += -(-len(run) // _PUNCT_PER_TOKEN)
    for run in _SPACE_RUN.findall(text):
        total += len(run) / _SPACE_PER_TOKEN
    return math.ceil(total)


def estimate_tokens(text: str, chars_per_token: float | None = None) -> int:
    """Estimate how many tokens ``text`` uses.

    ``chars_per_token`` overrides the default ratio for callers that have measured
    their own data; when it is given, the result is always ``len(text) / ratio``.
    Without it, a JSON object or array is estimated from its character classes,
    because a flat ratio badly undercounts dense JSON. Other text uses the ratio.
    """
    if chars_per_token is None:
        if _is_json_container(text):
            return _estimate_json_tokens(text)
        chars_per_token = DEFAULT_CHARS_PER_TOKEN
    if chars_per_token <= 0:
        raise ValueError("chars_per_token must be positive")
    return math.ceil(len(text) / chars_per_token)


def fits_context(
    messages: Iterable[str],
    limit: int,
    reserved: int = 0,
    chars_per_token: float | None = None,
) -> bool:
    """Return whether ``messages`` fit in ``limit`` tokens, keeping ``reserved`` free."""
    used = sum(estimate_tokens(message, chars_per_token) for message in messages)
    return used + reserved <= limit
