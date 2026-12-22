"""Cheap token estimates for deciding whether messages fit in a context window."""

import math
from collections.abc import Iterable

DEFAULT_CHARS_PER_TOKEN = 4.0


def estimate_tokens(text: str, chars_per_token: float | None = None) -> int:
    """Estimate how many tokens ``text`` uses.

    ``chars_per_token`` overrides the default ratio for callers that have measured
    their own data.
    """
    if chars_per_token is None:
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
