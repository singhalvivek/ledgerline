# Risk 2: one live run, then seven check fixes measured by replay

The live run is commit `dfc8b28` (the code before risk 2), `gemini-3.5-flash-lite`, 2026-12-04 19:17 to
19:24 IST. It wrote 24/24 dev and 6/6 disputed documents. Six 503s were all recovered by the retry.
`*.replies` holds every raw reply, and `run.log` the console output.

Each fix was then measured by replaying those same replies (`predict --replay`), with no new requests.
The rows are cumulative.

| After | Missed reviews | False reviews | Caught by code | What moved |
|---|---|---|---|---|
| Live run, before risk 2 | 1 / 13 | 2 / 11 | 9 / 13 | missed: dev_015; false: dev_016, dev_021 |
| 1. Vendor matched by GSTIN, not printed name | 1 / 13 | 2 / 11 | 10 / 13 | dev_010 now caught by code |
| 2. GSTIN checksum | 1 / 13 | 2 / 11 | 10 / 13 | dev_010 `gstin_invalid` now from code too |
| 3. Missing date, number or total goes to review | 1 / 13 | 2 / 11 | 10 / 13 | no dev document has this gap |
| 4. Duplicates by supplier key, normalized number and FY | 0 / 13 | 1 / 11 | 11 / 13 | dev_015 caught; dev_016 no longer false |
| 5. Account number compared, not just the IFSC | 0 / 13 | 1 / 11 | 12 / 13 | dev_024 now caught by code |
| 6. Tax type for domestic documents only; buyer state from `buyer.json` | 0 / 13 | 1 / 11 | 12 / 13 | no dev document affected |
| 7. Dates read day first (month first for US vendors) | 0 / 13 | 1 / 11 | 12 / 13 | the model already returned ISO dates |

"Caught by code" counts documents that need review where the code checks alone raised at least one of
the labelled reasons.

Limits: this is one run of 24 documents, and the fixes were written while looking at them, so it is not
an estimate of production accuracy. dev_001 to dev_003 are also the prompt's examples.

Still open after risk 2:

- dev_013 (`suspicious_content`) depends on the model. There is no code check yet (risk 4).
- dev_012 is reviewed, but its `suspicious_content` is lost: the model misspelled the code as
  `suspiculous_content`, which becomes `processing_error`.
- dev_021 is a false review: the model added `vendor_new` for a vendor onboarded in 2023.
