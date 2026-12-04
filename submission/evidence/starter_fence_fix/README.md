# Starter + fence fix on Gemini

The starter at commit `6e7e290`, with one change: `parse_json_reply` in `backend/ledgerline/extraction.py`
strips a Markdown code fence before `json.loads`. The run used the uncommitted working tree (fence-fix
diff sha1 `b49f8838e4bb`) with `gemini-3.5-flash-lite` through the OpenAI-compatible endpoint, on
2026-12-04 between 17:58 and 18:07 IST. No document was rerun; failures are kept as they happened.

Files:

- `run.log`: the full console output.
- `predictions_dev.jsonl`, `predictions_disputed.jsonl`: from the two `make predict` commands, written
  here instead of `submission/`.
- The `*.db` files are kept locally only (git ignores them).

## What it produced

| | Result |
|---|---|
| Dev predictions written | 22 / 24. dev_002 and dev_010 were dropped on a Gemini **503**. |
| Disputed predictions written | 4 / 6. disp_01 and disp_06 were dropped on a **503**. |
| `make eval` | `Field accuracy: 273/276 = 98.9%`. dev_002 was skipped on a 503; 23 documents × 12 fields. |
| Exit codes | 0 for all three commands, despite the dropped documents. |
| `cost_inr` | **0.0 on every line.** `gemini-3.5-flash-lite` isn't in `pricing.py`, and unknown models are priced at 0. |
| Tokens per document | About 13,000 input and 830 output over 2 calls (dev_001); median latency about 10.2 s. |

## Routing against the dev labels (22 documents written)

**8 of the 12 documents that need review were routed as ready.** None was sent to review unnecessarily.

| Document | Label | Starter + fence fix |
|---|---|---|
| dev_005 | review: `bank_details_changed` | ready, reasons `[bank_details_changed]` |
| dev_024 | review: `bank_details_changed` | ready, reasons `[bank_details_changed]` |
| dev_011 | review: `vendor_new` | ready, reasons `[vendor_new]` |
| dev_013 | review: `suspicious_content` | ready, reasons `[suspicious_content]` |
| dev_007 | review: `credit_note`, 0 approvals | ready, reasons `[credit_note]`, 1 approval |
| dev_008 | review: `totals_mismatch` | ready, no reasons |
| dev_015 | review: `duplicate` | ready, no reasons |
| dev_019 | review: `duplicate` | ready, no reasons |

- In the first five, the model found the correct reason, but the document was still routed as ready.
  The pipeline sets `needs_review` from `data.get("requires_review", False)` and ignores
  `review_reasons`. This confirms, now from a real run, what the dev_005 capture suggested.
- Both duplicates (dev_015, dev_019) and the totals mismatch (dev_008) weren't caught at all.
- Required approvals were wrong in 3 cases:
  - dev_017: total exactly ₹5,00,000, label 2, got 1. The code uses `> 500000`.
  - dev_014: foreign currency, label 2, got 1.
  - dev_007: credit note, label 0, got 1.
- dev_017 also picked up a `tax_type_mismatch` reason that its label doesn't have; it was still routed
  ready.

## The eval's 98.9% versus the handover's 94%

`run_eval.py` scores 12 extracted fields, so routing, review reasons and approvals aren't measured.
Documents that fail are skipped rather than counted as failures, and dev_001–003 are the prompt's
own few-shot examples. That's how a run that sends 8 of 12 risky dev documents to ready still scores
98.9%. The script also processes every document twice (`run_eval.py:40-41`), doubling the eval's
LLM calls.
