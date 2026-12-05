# Decisions

## Architecture

**What the model does.** One call per document. It reads the text and returns the fields in the output contract. It can add one review reason, `suspicious_content`, or say it couldn't read the document.

**What the code does, and why.** Everything that decides money: the policy checks, routing and approvals. The model can add a reason but never clear one. In the starter, the model found the right reason on 5 documents that still went to ready. When it was asked to check its own reply, it replaced a misread GSTIN with the one on file and recalculated an amount (disp_05). Code gives the same answer every time, and it can be tested.

**Prompts and outputs.** The prompt holds the masked document, the policy text and one invented example. It asks for JSON with fixed keys. The code turns amounts into Decimal and reads dates by the vendor's country. A reply with missing or malformed keys goes to review as `processing_error`. The GSTIN, number, total, taxes, bank details and line amounts must be printed in the original document, or it goes to review. A failed document is saved and reviewed, never skipped.

**Hostile documents.** The document can't change routing, because routing doesn't come from the model. `suspicious.py` checks the original text for markup and for text addressed to automated systems, and the UI shows vendor notes as text. The pattern list caught only 4 of 14 new phrasings, so the model can add the reason too.

**What leaves Meridian.** Only the masked document, the policy text and the example. Every bank account becomes a placeholder, and nothing is sent if one might remain. The vendor master and payment history stay local. Limits: masking can miss short or split accounts that aren't on file, and the full policy text is more than the task needs (policy 5.2).

## Part 4: what I went deep on, and why

**B, survive production, in a small version: one fallback model.**

**Why B.** Meridian's question for next month is whether every invoice can go through Ledgerline. The evaluation shows the code checks catch the problem documents (`EVAL_REPORT.md`). What's left is staying up on a provider that returned 503s through every run, within the CTO's ₹1.50 and 10 s. A would make reviewers faster, but it doesn't change whether a document is routed safely, and reviewers can already see each reason, with the flagged rules' explanations. C had no idea that beat these two.

**What we already had**

- **Retries.** Each call is retried up to 4 times on 429 and 5xx errors, waiting about 2, 4 and 8 s, or the provider's `Retry-After`. Read timeouts aren't retried, because that request may already have been billed. In the final live run, 30 documents took 33 requests: three 503s, all recovered.
- **`processing_error`.** A document that can't be read reliably goes to review, never dropped. That covers the provider failing after its retries, a reply that isn't JSON, a value that isn't printed in the document, a missing required field, and an amount that can't be read. This is safe, but each one costs about ₹85 of AP time.
- **Cost:** ₹0.16 a document (₹0.16 to ₹0.18 across runs), against the CTO's ₹1.50.
- **Response time:** p95 was 13.5 s and 29.0 s in the two runs in `EVAL_REPORT.md` (13.8 s in the final run). That is over the 10 s target, on a free tier with retry waits.

**What I added**

- **`LLM_FALLBACK_MODEL`**, with an optional `LLM_FALLBACK_PROVIDER` that defaults to the main provider. It is off unless set.
- **When it runs:** if the main model's reading would go to review as `processing_error`, the fallback model reads the document once. Its reply goes through the same masking and the same code checks, and is used only if it passes. Otherwise the main model's reading is kept, fields included, and the document goes to review as before.
- **When it doesn't run:** never for a real review reason, such as a changed bank account or a duplicate. A second model must not get a second vote on a finding. Never when masking refused to send the document.
- **Records:** every reply that was paid for counts in the document's usage and cost. The batch command saves the fallback's replies in `<output>.replies.fallback`, so `--replay` still works.
- **Tests:** 13 offline tests in `backend/tests/test_fallback.py`. There was no live run.

**What it costs.** Only a document that would have been a `processing_error` pays for a second call. That happened to 0 of the 30 documents in the final run, so it would have cost nothing there. Each rescue saves about ₹85 of review for the price of one call. Response time only grows for those documents, so p95 stays the same while they are under 5% of the total.

**What I didn't do, and why**

- **No cheapest-model search or cost and quality table.** That needs live runs of several models on the dev and held-out sets, on a free-tier quota. It is the first thing I would do next.
- **No fallback model has been measured.** Before switching one on:
  1. Choose the model, and add its price to `llm/pricing.py`, or its cost shows as null.
  2. Run the dev and held-out sets on it alone.
  3. Run the fallback once with the main model forced to fail.
- **No second vendor.** The CTO allows no new vendors this quarter. A fallback model from the same provider gets past one overloaded model, but not a full Gemini outage. Then documents go to review as `processing_error`: safe, but it costs AP time. The code can use another provider once the CTO agrees. Two OpenAI-compatible hosts can't be mixed, because there is one base URL and key.
- **No escalation to a bigger model when a check fires.** A finding is the code's, and a second model must not overrule it.
- **One fallback, tried once, with no chain.** Each step adds delay and cost, and a document both models fail on needs a person.
- **p95 isn't fixed.** On the free tier, retry waits dominate. A paid tier is the first lever, and I haven't measured one.

## Replies to stakeholders

### Anita Rao, CFO
Yes, we can go live next month, on one condition: for the first 450 invoices, someone also checks each one by hand, including the ones Ledgerline marks ready. The approval click under ₹10,000 stays for now. Removing it would save up to ₹89,000 a month. But if those invoices have problems as often as the rest, up to 28 bad ones a month could be paid with nobody looking, and policy 4.3 requires an approval. We'll decide after the first month, from what the 450 show. I won't let the AI fix GSTINs: one test invoice was a single character away from a real vendor's GSTIN, so a "fix" could pay the wrong vendor. Instead, I'll propose showing the reviewer the likely GSTIN from our records, so they only confirm it. That isn't built yet. It costs ₹0.16 an invoice.

### Farhan Sheikh, Head of AP
Any invoice whose bank details differ from our records now always goes to review. The code decides that, not the model. The phone call-back needs vendor phone numbers, and Sunil won't add them until there's a workflow that uses them which is out of scope for now. On the model: I used a cheaper one, plus a fallback model for when its reading fails. The fallback is built but not tested live yet. On the 24 test invoices, it sent 0 of 13 problem invoices to ready, against 8 for the old setup on the same model, because the checks that matter are now in code. Showing reviewers where each value came from isn't built yet. Double payments are fixed: the database allows only one payment per invoice.

### Deepak Menon, CTO
Anthropic's $165 is the right number: about ₹14,500 for 2,400 documents, or ₹6 a document. The dashboard's ₹15 was 1,000 times too low because the price table was wrong. That's fixed. On the model I tested, cost is ₹0.16 a document, well under your ₹1.50. p95 is not under 10 s: it was 13.5 s in one run and 29 s in another, on a free tier where waiting between retries takes most of the time. A paid tier is the first thing to try, and I haven't measured it yet. That model is Gemini, which would be a new vendor. It needs your OK, or the same test on a cheaper Anthropic model. We have done no fine-tuning -- we have only 24 labelled invoices, far too few. The decisions about risky invoices are made by code checks, and fine-tuning won't change those.

### Priya Natarajan, Data Protection Officer
Yes, we were sending vendor/bank details to LLM earlier. Every invoice made 2 calls, and each included the account numbers of all 37 vendors on file, about 6,000 calls a month, and 29 of the 30 test invoices also sent their own account. That's fixed. Account numbers are replaced with placeholders before anything is sent and put back afterwards. If one might still be in the text, nothing is sent. In the last run, 0 vendor accounts were sent, and 0 of the 30 invoices sent their own, with routing unchanged. What goes to the provider now is the invoice text, with accounts masked, and the policy text. I can't promise zero for every future invoice: an account number printed in an unusual format might not be recognised.

### Sunil Joshi, Finance Controller
I agree that review mustn't become the bottleneck. In the first month only, the AP team also checks the first 450 invoices by hand. After that, only flagged invoices go to review: about 390 of 3,000 a month (13%), if Ledgerline flags only real problems. That's well under half, and the 450 will show whether it holds. I'm not changing your policy. The approval click under ₹10,000 stays, and anything I'd change comes to you as a proposal. You're right not to add a phone field yet, because the call-back workflow isn't designed. I'll bring you the design first, then ask for the field.

### Ravi Kulkarni, contractor
The point about policy changes is ok, and I haven't removed the model. It still reads every document, handles new layouts and can raise its own reasons. But the decisions that move money are now in code. On the 24 test invoices, the old setup sent 8 of 13 problem invoices to ready. In 5 of those, the model had named the right problem and routing ignored it. With the checks in code, it sent 0 of 13. A prompt edit goes live untested; a code change has tests that fail. Names written five different ways are handled by matching vendors on GSTIN, not by name. For same-day policy edits, I'll propose moving the limits and approval counts into a settings file Finance can edit. That isn't built yet.

## Policy changes I propose

Each as a short proposal to the Finance Controller: what changes, why, and what it costs or risks.

1. **Line arithmetic** (built, `LEDGERLINE_FLAG_LINE_ARITHMETIC`): check quantity × rate on every line, and ₹85 or more difference with GST goes to review. disp_05 charged ₹649 extra and the policy lets it pass. Flags only disp_05 of 50. Risk: a vendor can add under ₹85 every time, so track it per vendor (not built).
2. **Dated after the email** (built, `LEDGERLINE_FLAG_DATED_AFTER_EMAIL`): an invoice dated after its email was sent goes to review with both dates. disp_06 is dated 25 June in an email from 28 April, so the vendor looks 97 days old instead of 39 and skips the new-vendor check. Flags only disp_06 of 50. Risk: only emails have a sent date.
3. **GSTIN check on foreign-currency invoices** (not built): if the vendor has a GSTIN, check and match it too, and keep 2 approvals. disp_03 is an Indian vendor billing in foreign currency, so today it is matched by name only. Cost: very few invoices.
4. **Suggest the GSTIN, don't fix it** (not built): if a GSTIN fails and one on file is one character away, show it to the reviewer to confirm. Still goes to review. A wrong auto-fix can pay the wrong vendor (dev_010 is one character from a real vendor). Cost: none, review gets faster.
