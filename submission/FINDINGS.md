# Findings

## The three fixes I would ship first, and why

1.
2.
3.

## My top eight, ranked by business risk

Copy this block for each, numbered F1 to F8, most serious first. For F1 to F3, add the evidence from your own run of the starter and an estimate of what it could cost Meridian in rupees.

### F1: short title

- **Severity:** critical, high, medium or low
- **Why it ranks here:**
- **Where:** files and functions
- **What's wrong:**
- **Impact:** what goes wrong for Meridian, with a dev-set example if you have one
- **How I found it:** reading, running, an eval, or my AI tool (which one, and how did you verify it?)
- **Evidence from my run (F1 to F3):** the document, and what the starter actually produced
- **What it could cost Meridian (F1 to F3):**
- **Fix:** commits
- **Regression test:** test name (it fails before the fix and passes after)
- **Status:** fixed, partly fixed, or not fixed (and why)

## Everything else I found (one line each)

## Found but not fixed

_Where Part 1 stops, most serious first within each group. Where a line gives a result or says "checked", it was run; the rest is from reading the code._

**Payments and approvals**

- **No login.** `user_id` and the organisation come from the request, so "two different people" holds only if callers are honest. Anyone who can reach the API can approve.
- **Documents the starter already processed keep their old routing.** A database from before these fixes still holds invoices marked ready that the new checks would send to review. They need to be processed again before anyone approves them, in a fresh database: in the same one, each would be flagged as a duplicate of itself.
- **Double payments already in an existing database** are reported in the log at start-up, not cleaned up.
- **A reviewer can't correct an extracted value.** A document with no total can only be rejected and uploaded again.
- **A corrected invoice sent again under the same number after a rejection** is flagged `duplicate`, so it can't be approved. The policy's wording ("already exists") has no exception for rejected invoices.

**Checks**

- **The policy doesn't compare quantity x rate with the line amount.** disp_05 prints 4 x 3,850.00 as 15,950.00 and, under the written policy, comes out ready. Behind `LEDGERLINE_FLAG_LINE_ARITHMETIC` (off by default), the differences on an invoice are added up with GST, and ₹85.00 or more goes to review as `line_amount_mismatch`, with the difference shown to the reviewer: ₹649.00 for disp_05. Checked: of the 50 dev, disputed and held-out documents it flags only disp_05. See `RULINGS.md`.
- **`vendor_new` uses the invoice's own date, which the vendor chooses.** disp_06 is dated 25 June 2026 in an email sent on 28 April. By its own date the vendor is 97 days old and it comes out ready; by the email's date it is 39. The policy says to use the invoice date, so `vendor_new` still does. Behind `LEDGERLINE_FLAG_DATED_AFTER_EMAIL` (off by default), an emailed invoice dated after the email was sent goes to review as `dated_after_email`, with both dates shown. Checked: of the 50 documents it flags only disp_06. See `RULINGS.md`.
- **`suspicious_content` is a list of English patterns.** On 14 attack phrasings written afterwards it caught 4. The model can add the reason too, and the bank, duplicate and GSTIN checks don't depend on it.
- **The "appears in the document" check doesn't know what a number is for.** It shows that a value is printed somewhere, not that it is the total rather than, say, the subtotal.

**Bank accounts and the LLM provider**

- **Masking can miss an account that isn't on file**, if it is short or split up with no bank word or label near it, or spelled out in words. In generated tests 10 of 55,440 got through on the formats I tuned for. On 16,000 in fresh formats it was 2,700, then 250 after I added the missing labels. Unbroken numbers of nine digits or more never got through. Limits are in `evidence/masked_accounts/README.md`.
- **The full policy text is still sent with every document.** It holds no vendor data, but the model now decides only `suspicious_content`, so most of it isn't needed (policy 5.2) and it is the largest part of the prompt.

**Running it**

- **Response time is over the CTO's 10 seconds.** p95 was 20.6 s on 30 documents, on a Gemini free tier that was returning 503s. For Part 4.
- **The API stops answering while a document is uploading.** Checked: a health request sent during a 4-second model call waited for it to finish. This may be part of why the Approve button "is slow" (handover note).
- **No fallback when the provider is down.** After 4 attempts the document goes to review as `processing_error`. For Part 4.
- **Very long invoices may not fit in the reply.** The limit is 2,000 output tokens on OpenAI-compatible providers. A cut-off reply goes to review as `processing_error`, so nothing is paid wrongly. Not tested; the dev documents average under 400.
- **The batch command ignores other file types without saying so**, including `.TXT` in capitals. Checked: `B.TXT` and `c.pdf` got no line. The contract names only `.txt`, `.eml` and `.json`.
- **The review UI has not been clicked through in a browser** since I changed it. It type-checks and builds, and the server rules behind it are tested.
- **`eval/run_eval.py` is still the starter's.** It scores fields, not routing. For Part 3.

## Things I'm not sure are problems at all
