# Held-out documents after two fixes: no longer unseen

The replies saved in `heldout_first_run`, replayed through commit `55df050`. No Gemini requests, so the cost and response
times are the first run's. `report.md` shows both runs side by side.

**The first run stays the main result.** Both fixes came from looking at it, so this score only shows that they work:

- `84bafae`: a quantity printed with a unit ("4.250 MT") no longer stops the document. test_010 is now flagged
  `totals_mismatch`, its labelled reason, instead of `processing_error`.
- `55df050`: bank accounts are written without spaces (test_014).

Routing is the same in both runs, 20 of 20. Reasons went from 19 to 20 of 20, and fields from 307 to 320 of 320.

```bash
# from backend/
E=../submission/evidence
python -m ledgerline.cli predict --input ../data/invoices/heldout --reference ../data/reference \
    --output $E/heldout_after_fixes/mine_predictions.jsonl --replay $E/heldout_first_run/mine_predictions.jsonl.replies
python eval/score.py --labels ../data/ground_truth/heldout.jsonl --model gemini-3.5-flash-lite \
    --run "First run, unseen (2867fdd)=$E/heldout_first_run/mine_predictions.jsonl" \
    --run "After fixes, no longer unseen=$E/heldout_after_fixes/mine_predictions.jsonl"
```
