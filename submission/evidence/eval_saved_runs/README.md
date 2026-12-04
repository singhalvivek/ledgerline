# Scores from the saved runs

`backend/eval/score.py` on runs that were already saved. No Gemini requests. `report.md` is its output, unedited.

| Column | What it is |
|---|---|
| Starter, unmodified | `evidence/starter`, commit `ac24a63`. 0 of 24 dev and 0 of 6 disputed documents written (0/30). |
| Starter + fence fix | `evidence/starter_fence_fix`. The starter plus one change, reading replies wrapped in a code fence. The main baseline. |
| Mine (2867fdd) | `mine_2867fdd_dev.jsonl`: the replies in `evidence/masked_accounts` replayed through commit `2867fdd`. |

All on `gemini-3.5-flash-lite`. To reproduce, from `backend/`:

```bash
E=../submission/evidence
python -m ledgerline.cli predict --input ../data/invoices/dev --reference ../data/reference     --output $E/eval_saved_runs/mine_2867fdd_dev.jsonl --replay $E/masked_accounts/predictions_dev.jsonl.replies
python eval/score.py --labels ../data/ground_truth/dev.jsonl --model gemini-3.5-flash-lite     --examples dev_001,dev_002,dev_003     --run "Starter, unmodified=$E/starter/baseline_predictions_dev.jsonl"     --run "Starter + fence fix=$E/starter_fence_fix/predictions_dev.jsonl"     --run "Mine (2867fdd)=$E/eval_saved_runs/mine_2867fdd_dev.jsonl"
```

## What not to read into it

- **Response times aren't comparable.** The runs were hours apart on a free tier returning 503s. Mine includes
  retry waits. The starter doesn't retry, so its documents that hit a 503 have no time at all.
- **Cost may be too low for both.** These runs were made before thinking tokens were counted.
- **My version was written while looking at these 24 documents.** 24 of 24 is not an estimate for new ones.
- **The starter's 94.4%** (examples left out, failures wrong) is close to the handover's 94.2% by coincidence. The
  gap to 100% is dev_010, lost to a 503, plus two wrong fields.
