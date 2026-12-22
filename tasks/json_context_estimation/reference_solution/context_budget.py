"""Cheap token estimates for deciding whether messages fit in a context window."""

import json
import math
import re
from collections.abc import Iterable

DEFAULT_CHARS_PER_TOKEN = 4.0

# How BPE tokenizers tend to split JSON: random strings such as base64 into short pieces,
# digits in groups of up to three, common words whole, short runs of punctuation together.
_JSON_PIECE = re.compile(
    r"(?P<random>(?=[A-Za-z+/]{0,40}\d)(?=[a-z\d+/]{0,40}[A-Z])"
    r"(?=[A-Z\d+/]{0,40}[a-z])[A-Za-z\d+/]{20,}=*)"
    r"|(?P<digits>\d+)|(?P<word>_?[A-Za-z]+)|(?P<space>\s+)|(?P<punct>[^A-Za-z\d\s]+)|(?P<other>.)"
)
_CHARS_PER_TOKEN_BY_KIND = {"random": 1.35, "digits": 3, "word": 7, "punct": 3}


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _is_json_container(text: str) -> bool:
    if not text.lstrip().startswith(("{", "[")):
        return False
    try:
        # Python would reject integers over 4,300 digits and accept NaN. JSON is the reverse.
        json.loads(text, parse_int=str, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return False
    return True


def _estimate_json(text: str) -> int:
    total = 0.0
    for match in _JSON_PIECE.finditer(text):
        kind, length = match.lastgroup, match.end() - match.start()
        if kind in ("random", "word"):
            total += max(1.0, length / _CHARS_PER_TOKEN_BY_KIND[kind])
        elif kind in _CHARS_PER_TOKEN_BY_KIND:
            total += math.ceil(length / _CHARS_PER_TOKEN_BY_KIND[kind])
        # A single space joins the word or mark after it, but not a number.
        elif match.group() != " " or text[match.end() : match.end() + 1].isdigit():
            total += 1
    return math.ceil(total)


def estimate_tokens(text: str, chars_per_token: float | None = None) -> int:
    """Estimate how many tokens ``text`` uses.

    By default JSON objects and arrays are estimated from their structure, and all
    other text at ``DEFAULT_CHARS_PER_TOKEN``. ``chars_per_token`` overrides both for
    callers that have measured their own data.
    """
    if chars_per_token is None:
        if _is_json_container(text):
            return _estimate_json(text)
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
