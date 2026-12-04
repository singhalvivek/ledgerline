# Round 1: starter and mine, back to back

2026-12-04, 22:56 to 23:05 IST, `gemini-3.5-flash-lite`, 24 dev documents, 79 requests. Run with
`backend/eval/compare_live.py` (`run.log` has the settings) and scored with `backend/eval/score.py` (`report.md`).

- **Starter + fence fix:** commit `2f756a6`. **Mine:** commit `2867fdd`. Each ran from its own exported copy.
- Both versions ran on a document within seconds of each other, and which went first alternated.
- **The starter never retries.** The script retried its failed requests the way mine does, and both results are kept:
  "with retries" shows what its logic does; "as built" leaves out the four documents that a failed first attempt
  would have lost.
- `calls.jsonl` has every request: time, status, the provider's token counts and the reply. Tokens in the predictions
  files come from those counts. No thinking tokens were billed for either version.
- Retries are included in the response times unless the table says otherwise.

My version was written while looking at these 24 documents. `heldout_first_run` is the test on new ones.
