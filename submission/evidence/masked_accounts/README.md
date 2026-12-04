# Bank accounts no longer sent, and the cost corrected

Live run of 2026-12-04, 21:44 to 21:49 IST, `gemini-3.5-flash-lite`, on commit `851c650` plus the masking
change. All 30 documents were written in 34 requests (four 503s, each recovered by the retry). `*.replies` holds the raw
replies, which contain placeholders instead of account numbers.

"Before" is the `before_risk2` live run replayed through commit `851c650`. Both columns use one call per
document and are scored the same way.

| | Before | After |
|---|---|---|
| Vendor accounts on file inside every prompt | 37 | 0 |
| Documents whose own account was sent | 29 of 30 (dev_014 has none) | 0 of 30 |
| Missed reviews (dev) | 0 / 13 | 0 / 13 |
| False reviews (dev) | 0 / 11 | 0 / 11 |
| Caught by code (dev) | 13 / 13 | 13 / 13 |
| Review reasons exactly right (dev) | 24 / 24 | 24 / 24 |
| Fields equal to the label, case-sensitive (dev) | 382 / 384 | 374 / 384 |
| Input tokens per document | 7,388 | 2,943 |
| Cost per document at list price | ₹0.28 | ₹0.16 |
| Latency p50 / p95 | 5.4 s / 13.6 s | 7.6 s / 20.6 s |

- **Fields.** Nine of the ten differences are supplier names that the document prints in capitals. The old
  prompt held the vendor master, so the model returned its spelling. No GSTIN, account, IFSC, date or amount differs.
  The code now uses the normal spelling when the document also prints it, as in "for Sitara Industrial
  Supplies Pvt. Ltd.". Replaying these replies with that change gives 383 / 384, with routing unchanged. The one left is
  dev_015's invoice number, printed `SIS / 26-27 / 0018` and labelled without the spaces. The table
  and the saved predictions show the run before that change.
- **Latency** is from two separate runs on a free tier that was returning 503s. It includes retry waits. It
  is above the CTO's target of 10 s at p95 in both runs.
- **Cost** was worked out from the recorded tokens after the price table was fixed. The predictions files
  were rewritten by replaying the same replies with the corrected prices. Only `cost_inr` changed.
- The fixes were written while looking at these documents, so this is not an estimate of production accuracy.

## The CTO's question: $165 or ₹15?

The bill is right. The price table held dollars per thousand tokens but divided by a million, so the
dashboard was 1,000 times too low: ₹15 should read about ₹15,000, which is about $170.

As a check, the starter's two calls per document used 12,786 input and 757 output tokens. At Opus 5.5 prices that is ₹5.83 per
document, or about $159 for 2,400 documents. The tokens were counted by Gemini, so this is approximate.

## What masking can still miss

An unbroken number of nine or more digits is always masked, and so is any account on file in any spacing.
What can get through is an account not on file that is written unusually: under nine digits or split by spaces,
with no bank word or account label near it, or spelled out in words. An encoded account, such as base64,
is either masked or stops the document from being sent.
