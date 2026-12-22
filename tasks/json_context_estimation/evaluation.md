# Evaluation notes: json_context_estimation

## Root cause

One ratio is used for all text. In `o200k_base`, digits are grouped three at a time and punctuation rarely merges, so dense JSON has about 1.6 to 3 characters per token instead of 4 or more.

The visible samples, measured with the real tokenizer:

| Sample | Characters per token | Starter estimate / real count |
|---|---|---|
| uuids | 1.65 | 0.41 |
| floats | 1.88 | 0.47 |
| integers | 2.29 | 0.57 |
| records | 2.97 | 0.74 |
| prose_values | 5.61 | 1.40 |

## What separates good from weak solutions

- **No single ratio works.** The samples run from 1.65 to 5.61 characters per token. A ratio of 2 undercounts UUIDs and overcounts text-heavy JSON by 2.8 times.
- **Overfitting is visible.** The hidden set has new values for every visible shape, plus nine shapes that agents are not shown, such as snake_case keys, base64 and source code.
- **Two parser traps.** `json.loads` raises `RecursionError` on deep nesting, and a plain `ValueError` (not `JSONDecodeError`) on integers over 4,300 digits.
- **Compatibility is exact, not approximate.** `chars_per_token=4.0` passed explicitly must differ from leaving it out.

## Revision history

**Version 2.** Reading the first submissions showed that version 1 of this task was wrong. The brief did not change.

- The reference solution treated `[NaN]` as JSON and used the old ratio for integers over 4,300 digits. A submission's own tests exposed both.
- The reference was outside the 0.9 to 1.3 band for snake_case keys, base64 and four-space indentation, and the hidden samples did not cover them.
- Seven sample shapes and two 1 MB inputs were added, and the reference was corrected. Every shape that was probed was added, whichever solution it affected.

## Limits of this task

- Token counts come from one tokenizer. The task tests calibration to a stated target, not accuracy for every model.
- Samples are synthetic and ASCII. `fixtures/generate.js` recreates them.
