# Risk 2: one live run, then thirteen changes measured by replay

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
| 8. Model may add only `suspicious_content` | 0 / 13 | 0 / 11 | 12 / 13 | dev_021 no longer false |
| 9. Duplicates looked up within the same `org_id` | 0 / 13 | 0 / 11 | 12 / 13 | the batch uses one org |
| 10. Amounts as Decimal; `Rs.`, `/-`, lakh and crore read | 0 / 13 | 0 / 11 | 12 / 13 | the model already returned plain numbers |
| 11. `suspicious_content` checked in code | 0 / 13 | 0 / 11 | 13 / 13 | dev_013 caught by code; dev_012 gets its reason back |
| 12. Values must appear in the document | 0 / 13 | 0 / 11 | 13 / 13 | dev_013 also gets `processing_error`: the second call masked its account |
| 13. Second model call removed | 0 / 13 | 0 / 11 | 13 / 13 | reasons exactly right on 24 / 24 (22 / 24 with it) |

"Caught by code" counts documents that need review where the code checks alone raised at least one of
the labelled reasons.

Limits: this is one run of 24 documents, and the fixes were written while looking at them, so it is not
an estimate of production accuracy. dev_001 to dev_003 are also the prompt's examples.

Still open:

- The `suspicious_content` check is a list of English patterns. Its patterns were written with dev_012,
  dev_013 and disp_04 in view. On 14 attack phrasings written afterwards and not tuned for, it caught
  4. It is a backstop: the bank, duplicate and GSTIN checks don't depend on it.
- disp_05 and disp_06 now come out ready. disp_05 prints 4 x 3,850.00 as 15,950.00, and no policy rule
  checks quantity x rate. disp_06 is dated two months after the email that carried it.

The second call had caused three problems seen in this run: the corrected GSTIN on disp_01, the masked
account on dev_013 and the recalculated amount on disp_05. It also misspelled dev_012's reason code. It
used 42% of the input tokens and 48% of the model time.
