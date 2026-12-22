# Estimate tokens for dense JSON

`context_budget.py` decides whether messages fit in a model's context window. It estimates tokens as one per four characters.

## The problem

That ratio suits English prose. Dense JSON, such as arrays of numbers, IDs and short keys, uses far more tokens per character. The estimate can be less than half the real count, so `fits_context` accepts requests that the model then rejects.

`tests/json_samples.json` holds examples as `{name, text, tokens}`, where `tokens` is the real count from the `o200k_base` tokenizer.

## What to do

Make the default estimate accurate for JSON without a tokenizer or any new dependency.

1. **Accuracy.** For an ASCII JSON document of at least 100 tokens, the estimate must be between 0.9 and 1.3 times the real count. This applies to JSON in general, not only to the samples: compact or indented, numeric or text-heavy.
2. **What counts as JSON.** The whole text parses as a JSON object or array, with optional surrounding whitespace.
3. **Everything else is unchanged.** For any other text the result must be exactly what it is today. That includes bare JSON scalars such as `42`, and text that only looks like JSON, such as `[note] call back` or a truncated document.
4. **Explicit ratios win.** When a caller passes `chars_per_token`, the result must be exactly what it is today, even for JSON.
5. **Robustness.** The functions must not raise for any string, and must handle a 1 MB document in a few seconds.

## Constraints

- Keep the public API: function names, parameters, defaults, return types and raised errors.
- `fits_context` must use the improved estimate.

## Deliverables

- Change only `context_budget.py`, and add tests under `tests/`.
- Write `EXPLANATION.md` (at most 200 words): the root cause, how to reproduce it, what you changed and any trade-off.

Python standard library only. `pytest` and `hypothesis` are available for tests.
