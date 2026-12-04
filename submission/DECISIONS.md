# Decisions

## Architecture

What the model does, what code does, and why. How prompts and outputs are designed. How hostile documents are handled. What data leaves Meridian's systems.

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

### Farhan Sheikh, Head of AP

### Deepak Menon, CTO

### Priya Natarajan, Data Protection Officer

### Sunil Joshi, Finance Controller

### Ravi Kulkarni, contractor

## Policy changes I propose

Each as a short proposal to the Finance Controller: what changes, why, and what it costs or risks.
