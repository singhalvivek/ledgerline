# Starter run on Gemini: dev_005

Unmodified starter at commit `ca713e2`, run through WSL with `LLM_PROVIDER=openai_compat`,
`LLM_MODEL=gemini-3.5-flash-lite` (Gemini's OpenAI-compatible endpoint). Two requests in total.

## 1. Batch command, one document (2026-12-04 17:14 IST)

The same command `make predict` runs, with `--input` set to a folder holding only `dev_005.eml`.

- `dev_005_run.log`: the starter printed `[skip] dev_005.eml: Expecting value: line 1 column 1 (char 0)`
  and `wrote 0/1 predictions`, then exited 0.
- `predictions_dev_005.jsonl`: empty. The document has no line at all, although the output contract says
  never to skip one.
- The run database recorded 0 rows in `llm_calls`, although one request was made and billed.

## 2. Raw reply to that first call (2026-12-04 17:45 IST)

`capture_raw_reply.py` rebuilds the starter's exact extraction prompt with the starter's own functions
and sends it once.

- `dev_005_raw_reply.txt`: the reply, unedited.
- `dev_005_raw_reply.meta.json`: tokens, latency, and the result of the starter's own `json.loads`.

What it shows:

- **Why the document was skipped.** The reply is wrapped in a Markdown fence (```` ```json ````). The
  starter calls `json.loads` on it with no cleanup, which fails at character 0.
- **The model got the business answer right.** It flagged `bank_details_changed`. The email says the
  bank account changed, and the account and IFSC it gives (`7781002233445` / `ORBK0002211`) differ
  from the vendor master entry for V0036 (`0732201004411` / `TALB0000732`).
- **The answer is under the wrong key.** The model used `needs_review`, but the prompt asks for
  `requires_review`, and `pipeline.py:63` reads `data.get("requires_review", False)`. If the fence had
  parsed, this ₹1,41,600 bank-change invoice would have been routed as `ready_for_approval`. That
  still depends on the second (verify) call, which never ran, so it is inferred from the code, not
  observed.

## 3. Full baseline, dev and disputed (2026-12-04 17:49–17:52 IST, commit `ac24a63`)

The two `make predict` commands, with output sent here instead of `submission/predictions_*.jsonl`.
`baseline_run.log` has the full output; `baseline_predictions_dev.jsonl` and
`baseline_predictions_disputed.jsonl` are both empty.

- **0 of 30 documents written** (0/24 dev, 0/6 disputed), and both commands exited 0.
- 29 documents failed on the same Markdown fence (`Expecting value: line 1 column 1`). This includes
  dev_001–003, the prompt's own few-shot examples.
- dev_015 failed on an HTTP **503 Service Unavailable** from Gemini. The client has no retry, so a
  single transient provider error drops the document. dev_015's label is `duplicate`.
- About 30 requests were spent: one per document, because each one failed on its first call. None
  is recorded in `llm_calls`.
- `make eval` was not run. It re-runs all 24 dev documents through the model and would fail the same
  way.
