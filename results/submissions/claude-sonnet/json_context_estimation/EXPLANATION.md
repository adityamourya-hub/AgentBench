# Token estimates for JSON

**Root cause.** Four characters per token fits English prose. JSON splits much more often: digits group in threes at most, punctuation costs tokens, and random IDs break into short pieces.

**Reproduce.** With the original code, `estimate_tokens` on the `floats` sample in `tests/json_samples.json` returns less than half its `tokens` value.

**Change.** When no `chars_per_token` is given and the text parses as a JSON object or array, the estimate counts digits, words, punctuation, escapes and whitespace separately. Other text and explicit ratios behave as before. All samples are within 0.94–1.03 of the real count. Run `python3 -m pytest`.

**Trade-offs and limits.**
- The weights are heuristics fitted to these samples. No tokenizer was available, so accuracy on other JSON is not verified. Random letter-only strings, unusual vocabulary and long prose are the likeliest misses.
- JSON is parsed and then scanned, which costs more time than `len()`.
- `NaN`/`Infinity`, and nesting too deep for Python's parser, use the old ratio.
