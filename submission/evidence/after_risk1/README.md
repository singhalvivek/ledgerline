# After risk 1: routing decided in code

Commit `cefa7fa`, `gemini-3.5-flash-lite`, 2026-12-04 18:55 to 19:00 IST. Predict only, one run, no
document rerun. `run.log` is the console output; the `*.db` files are local only (git ignores them).

Written: 23/24 dev and 5/6 disputed. dev_001 (label: ready) and disp_03 were dropped on a Gemini 503.

## Against the dev labels (23 documents written)

| | Starter + fence fix (22 written) | After risk 1 (23 written) |
|---|---|---|
| Needed review, routed ready | 8 of 12 | **0 of 13** |
| Clean, sent to review | 0 of 10 | **3 of 10** (dev_016, dev_017, dev_023) |
| Wrong required approvals | 3 | 0 |
| `processing_error` | not implemented | **10 of 23** dev, 2 of 5 disputed |

The two runs dropped different documents, and each is a single run.

## The 0 missed is weaker than it looks

The code checks alone flagged 9 of the 13. The other four depended on the model's reply:

- dev_015 (duplicate): its only reason is `processing_error`. The duplicate check found nothing, because
  it compares invoice numbers without normalizing them (`SIS / 26-27 / 0018`).
- dev_010 (label `gstin_invalid`, `vendor_unknown`): reviewed for other reasons,
  `bank_details_changed` (from the model) and `processing_error`. The GSTIN checksum isn't checked and
  vendors are matched by name.
- dev_024 (bank details changed): only the model raised it. The code compares the IFSC, not the account.
- dev_013 (suspicious content): only the model raised it. There is no code check.

## The 3 false reviews

- dev_016: `duplicate` from the code check, which ignores the financial year.
- dev_017: `tax_type_mismatch` from the model (the code check found nothing), plus `processing_error`.
- dev_023: `processing_error` only.

## processing_error

Dev: 004, 008, 010, 012, 014, 015, 017, 018, 019, 023. Disputed: disp_02, disp_04.
It is the only reason on two of them, dev_015 and dev_023. This run didn't store raw replies, so its
own output can't show the cause.

`capture_both_replies.py` then captured both replies for dev_023 at the same commit (2 more requests):
`dev_023_raw_reply_1.txt` and `dev_023_raw_reply_2.txt`. Both answer `"needs_review": false` and have no
`requires_review` key, which `routing.model_reasons` treats as unreliable. The prompt's instructions ask
for `requires_review`, but its examples are the raw labels, which use `needs_review`. The other
documents probably failed the same way; only dev_023 was captured.
