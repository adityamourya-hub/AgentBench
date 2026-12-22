# Token estimate for dense JSON

**Root cause.** `estimate_tokens` divides the character count by a flat 4. That suits English prose. Dense JSON (digit arrays, UUIDs, short keys, punctuation) packs far more tokens per character, so the estimate can fall below half the real count and `fits_context` accepts requests the model rejects.

**Reproduce.** Take the `integers` entry in `tests/json_samples.json`: 828 characters, so the flat ratio gives 207 tokens, while the real `o200k_base` count is 361. Then run `python3 -m pytest tests/test_json_estimate.py`; the sample tests fail on the old code.

**Change.** When no `chars_per_token` is passed, and the whole text parses as a JSON object or array (optional surrounding whitespace), the estimate counts pre-tokenizer runs: digits in groups of 3, letters in groups of 8, punctuation in groups of 3, and whitespace at 1 token per 5 characters. Everything else keeps the flat ratio. Explicit ratios, validation and the public API are unchanged. Parsing failures and deep nesting fall back to the flat ratio, so the function never raises.

**Trade-off.** The constants were fitted to the 10 samples, all within 0.96–1.21 of the real counts. Without a tokenizer, accuracy on other JSON is not verified and could fall outside the 0.9–1.3 band.
