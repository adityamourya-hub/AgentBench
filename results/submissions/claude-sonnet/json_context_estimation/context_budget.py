"""Cheap token estimates for deciding whether messages fit in a context window."""

import json
import math
import re
from collections.abc import Iterable

DEFAULT_CHARS_PER_TOKEN = 4.0

# Pieces that roughly follow how BPE tokenizers pre-split text.
_PIECES = re.compile(
    r"(?P<escape>\\(?:u[0-9a-fA-F]{4}|.))|(?P<space>\s+)|(?P<digits>[0-9]+)|(?P<word>[A-Za-z]+)"
    r"|(?P<punct>[!-/:-@\[\]^_`{-~]+)|(?P<other>.)",
    re.DOTALL,
)
_REPEATS = re.compile(r"(.)\1{3,}", re.DOTALL)
_CASE_PARTS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")
_UNLIKELY_IN_WORDS = re.compile(r"[^aeiouy]{4}|q(?!u)|[jqxz][^aeiouy]")


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _is_json_container(text: str) -> bool:
    if not text.lstrip(" \t\r\n").startswith(("{", "[")):
        return False
    try:
        # Numbers stay strings, so very long integers are still accepted.
        json.loads(text, parse_int=str, parse_float=str, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return False
    return True


def _word_tokens(word: str, mixed: bool) -> float:
    """Cost of a run of letters; ``mixed`` means it touches digits, as in hex or base64."""
    if mixed:
        return max(1.0, len(word) * 0.6)
    total = 0.0
    for part in _CASE_PARTS.findall(word):
        if len(set(part)) == 1:
            total += math.ceil(len(part) / 8)
        elif _UNLIKELY_IN_WORDS.search(part.lower()):
            total += max(1.0, len(part) / 2)
        elif len(part) <= 11:
            total += 1.0
        else:
            total += len(part) / 7
    return total


def _estimate_json_tokens(text: str) -> int:
    total = 0.0
    for match in _PIECES.finditer(text):
        kind, piece = match.lastgroup, match.group()
        start, end = match.span()
        if kind == "escape":
            total += 3.0 if len(piece) == 6 else 1.0
        elif kind == "digits":
            total += math.ceil(len(piece) / 3)
        elif kind == "word":
            mixed = text[start - 1 : start].isdigit() or text[end : end + 1].isdigit()
            total += _word_tokens(piece, mixed)
        elif kind == "punct":
            # A long run of one character (a divider, say) compresses well.
            rest = _REPEATS.sub("", piece)
            total += sum(math.ceil(len(m.group()) / 8) for m in _REPEATS.finditer(piece))
            if rest:
                # A lone mark before a word usually shares that word's token.
                # After whitespace the mark takes that space instead.
                # Bare true, false and null do not merge with ",", ":" or "[".
                before_word = (
                    text[end : end + 1].isalpha()
                    and rest[-1] not in ",:["
                    and not (text[start - 1 : start].isspace() and len(rest) == 1)
                )
                marks = len(rest) - before_word
                total += math.ceil(marks / 3)
        elif kind == "space":
            # One space joins the next token, except before a number.
            if piece != " " or text[end : end + 1].isdigit():
                total += math.ceil(len(piece) / 64)
        else:
            total += 1.0
    return math.ceil(total)


def estimate_tokens(text: str, chars_per_token: float | None = None) -> int:
    """Estimate how many tokens ``text`` uses.

    JSON objects and arrays are estimated from their digits, words, punctuation
    and whitespace; other text is estimated from its length.

    ``chars_per_token`` overrides the default ratio for callers that have measured
    their own data.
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
