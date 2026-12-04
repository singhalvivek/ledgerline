# Evaluation report

**In short**

- On 20 new documents the code had never seen, my version sent **0 of 15** problem documents to ready, and 0 of 5 good ones to review.
- On the 24 dev documents, on the same model in the same minutes, the starter sent **8 of 13** problem documents to ready, even with retries added so that no document was lost. Mine sent 0 of 13.
- 15 documents are too few to call it safe. The true miss rate could still be as high as **18%**, about 70 documents a month.
- Cost is ₹0.16 to ₹0.18 a document, well under the CTO's ₹1.50. Response time is **not** under the 10 s target: p95 was 13.5 s and 29.0 s.

## Setup

- **Model:** `gemini-3.5-flash-lite` for every run, through Gemini's OpenAI-compatible endpoint, on the free tier.
- **Date:** 4 December 2026.
- **Starter:** the original code fails on all 30 documents on this model, because Gemini wraps its JSON in a code fence. So the baseline is the starter plus that one fix (commit `2f756a6`).
- **Mine:** commit `2867fdd`, from before the held-out documents existed.

| Set | Documents | Need review | What it is |
|---|---|---|---|
| Dev | 24 | 13 | Meridian's labelled set. I wrote my fixes while looking at it. |
| Held-out | 20 | 15 | Written by a separate AI chat that saw the policy, output contract and reference data, not the code. That same chat then checked every label with a second script and said itself that the check was not fully independent (`ai-logs/03_test_documents.md`). Committed (`bdf9c41`) before the run. |

`eval/score.py` scores saved predictions and makes no requests. To reproduce the dev table, from `backend/`:

```bash
R=../submission/evidence/live_round1
python eval/score.py --labels ../data/ground_truth/dev.jsonl --model gemini-3.5-flash-lite \
    --examples dev_001,dev_002,dev_003 --run "Starter, as built=$R/starter_as_built_predictions.jsonl" \
    --run "Starter, with retries=$R/starter_predictions.jsonl" --run "Mine=$R/mine_predictions.jsonl"
```

`eval/compare_live.py` made the live runs and does spend requests. Its settings are in each folder's `run.log`, and every reply is saved in `submission/evidence/`.

## What the "94%" actually measured

It measured how well the model copies 12 fields off the page. It says nothing about whether a risky invoice was stopped.

- **What it leaves out:** routing, review reasons, approvals, bank account, IFSC, round-off and line items.
- **Failed documents are skipped**, not counted as wrong. 94.2% isn't possible with all 24 documents and 12 fields (271/288 is 94.1%, 272/288 is 94.4%). It fits 23 documents (260/276), so one probably failed without being counted.
- **The answers to dev_001, dev_002 and dev_003 are in the prompt** as examples.

| Starter on Gemini | Its own metric | Examples left out, failures wrong | Routed correctly, examples left out |
|---|---|---|---|
| Unmodified | none: every document fails and the script divides by zero | 0/252 = 0% | 0 of 21 |
| With the fence fix, `make eval` | 273/276 = **98.9%** | can't be re-scored: it saves no answers | not measured |
| With the fence fix, saved run | 262/264 = 99.2% | 238/252 = **94.4%** | **12 of 21** |
| With the fence fix, live round 1, as built | 239/240 = 99.6% | 203/252 = **80.6%** | **11 of 21** |
| The same run, with retries added | 286/288 = 99.3% | 250/252 = 99.2% | 13 of 21 |

- The starter never retries, so its honest score depends mostly on how many 503 errors Gemini returned that hour: one lost document among the 21 in the saved run, four in round 1. The 94.4% being close to 94.2% is a coincidence.
- A version can score 99% on this metric and still send most of the risky invoices to ready.

## What I chose to measure, and why

1. **Missed reviews:** needed review, went to ready. This is the mistake that can pay a fraudster.
2. **Unneeded reviews:** good, went to review. ₹85 each, and slower payment to small vendors.
3. **Lost documents:** no line written. Nobody reviews or pays them, so I count them separately and as wrong.
4. **Reasons and approvals:** the right result for the wrong reason is luck (see test_010).
5. **Cost and response time,** from real calls, with retry waits included because that is how long the document waited.
6. **Fields,** all 16 in the contract, exact and case-sensitive.

Every rate comes with the lowest and highest true rate that still fits the count, each at 95% confidence.

## Main result: documents the code had never seen

| 20 held-out documents, mine | First run (main number) | After two fixes, no longer unseen |
|---|---|---|
| **Needed review, went to ready** | **0 of 15** (0% to 18%) | 0 of 15 |
| **Good, went to review** | **0 of 5** (0% to 45%) | 0 of 5 |
| Review reasons exactly right | 19 of 20 | 20 of 20 |
| Required approvals right | 20 of 20 | 20 of 20 |
| Fields right | 307 of 320 | 320 of 320 |
| Cost per document | ₹0.18 | same replies |
| Response time p50 / p95 | 4.3 s / 29.0 s | same replies |

The second column replays the same replies through the fixed code. I made those fixes after seeing the first result, so it shows that the fixes work, not how the system does on new documents. The starter wasn't run on this set.

## Starter versus mine, on the same model

Live round 1, 24 dev documents. Both versions ran on each document within seconds of each other, taking turns to go first.

| Metric | Starter + fence fix, as built | Starter + fence fix, with retries added | Mine |
|---|---|---|---|
| **Missed reviews** (needed review, predicted ready) | 6 of 10, plus 3 lost | 8 of 13 (35% to 83%) | **0 of 13** (0% to 21%) |
| **Unneeded reviews** | 0 of 10, plus 1 lost | 0 of 11 (0% to 24%) | 0 of 11 (0% to 24%) |
| Lost documents | 4 of 24 | 0 | 0 |
| Review reasons exactly right | 18 of 24 | 20 of 24 | 24 of 24 |
| Required approvals wrong | 3 of 20 written | 3 of 24 | 0 of 24 |
| Fields right | 314 of 384 | 377 of 384 | 383 of 384 |
| Cost per document (₹, list price) | 0.50 | 0.51 | **0.16** |
| Latency p50 / p95 (seconds) | 11.8 / 22.4 | 13.1 / 26.4 | **4.0 / 13.5** |

- **The starter often knew.** It raised `bank_details_changed` on both bank-change invoices and still sent one to ready, because routing read a different key from the model's reply. It never caught a duplicate.
- **Part of that is Gemini.** The starter's prompt asks for `requires_review` while its examples show `needs_review`. With only that corrected, the model's own decision missed 3 of 13 and flagged 1 of 11 good ones (`evidence/eval_saved_runs/starter_key_what_if.py`). Meridian ran the starter on Claude Opus, which may handle this differently, so 8 of 13 doesn't show what happened in October.
- **Why mine is cheaper and faster:** one call instead of two, and no vendor master in the prompt.
- **Costs are list prices.** The free tier charged nothing. At 3,000 documents a month, mine comes to about ₹500.

## Labels I disagree with

One label, **dev_015's invoice number**. The document prints `SIS / 26-27 / 0018` and the contract says "as printed", so the label `SIS/26-27/0018` is wrong. I left the label file as it is, and every other number in this report uses it. With the label corrected:

| | With the label as given | With the label as printed |
|---|---|---|
| Mine, fields | 383 of 384 | 384 of 384 |
| Starter with retries, fields | 377 of 384 | 378 of 384 |
| Routing, either version | – | no change |

I found no routing label that goes against the written policy. Whether the policy itself is right is a separate question (`RULINGS.md`).

## Failure analysis

| What happened | Cause | Status |
|---|---|---|
| **test_010** was right by luck. Its total is wrong, but the code stopped at a quantity printed `4.250 MT` and sent it to review as `processing_error`. A good invoice like it would have gone to review too. | Normalization | Fixed (`84bafae`). It now gets `totals_mismatch`. |
| **test_014**'s bank account kept its printed spaces. | Normalization | Fixed (`55df050`) |
| **Over 10 seconds** on 3 of 24 dev and 3 of 20 held-out documents. Three of the six had no failed request, only a slow reply. | Provider | Open. Part 4. |
| **A rate printed with a unit** (`58,400.00/MT`) still sends the document to review. No document in either set has one. | Normalization | Open. It costs a review, never a missed one. |
| **Suspicious text in unusual wording.** The code check caught 4 of 14 phrasings written to test it. The model can add the reason too. | Rules | Open |
| **Wrong quantity x rate** (disp_05) and **an invoice date the vendor chose** (disp_06) aren't caught. | Gap in the policy | See `RULINGS.md` |

**The starter's 8 misses** in round 1 have two causes. On 5 (dev_005, 007, 011, 013, 018) the model raised the right reason and routing ignored it. On 3 (dev_008, 015, 019) the model saw nothing, and the code's own checks for totals and duplicates only produced warnings. Its 3 wrong approval counts are three missing rules: a credit note needs 0, a foreign invoice 2, and an invoice of exactly ₹5,00,000 needs 2.

## How much to trust these numbers

- **Mine is better than the starter: fairly sure.** On the 13 dev problem documents, all 8 differences go my way. If the two were equally good, that would happen about 1 time in 100.
- **Mine is safe: not shown.** With no misses in 15, the true rate could still be 18%. To show under 5% takes 59 new problem documents with no miss, and under 1% takes 299.
- **The dev result can't be added to that.** I wrote the fixes while looking at those documents.
- **Each rule was tested only a few times:** 1 to 4 held-out documents per reason.
- **The held-out set is invented.** It is one AI's idea of a hard invoice, not Meridian's scans. Two of our offline tests also scanned that folder and reported something about test_014 and test_018 before the run. Nothing was changed because of it (`evidence/heldout_first_run/README.md`).
- **Variation between runs:** the starter missed 8 in both of its dev runs, but not the same 8. Mine got all 24 routings and reasons right on both sets of live dev replies.
- **Response times** come from a free tier returning 503s. A paid tier may differ, and I haven't measured one.
- **Not covered:** invoices with more than 5 lines, month-end load (about 400 documents a day), and small invoices. About 40% of Meridian's invoices are under ₹10,000, against 0 of 23 rupee documents in dev and 2 of 18 in held-out.

### What it could mean for a month

3,000 documents, 13% with a real problem (26 of 200 in the AP team's re-check), so about 390 problem and 2,610 good ones. These sets are far richer in problems than that, so I apply the rates to the production mix instead of reading them off directly.

| In a month | Mine, held-out first run | Starter with retries, dev |
|---|---|---|
| Problem documents sent to ready | 0 to 71 | 138 to 325 |
| Good documents sent to review | 0 to 1,176 (₹0 to ₹1.0 lakh) | 0 to 622 (₹0 to ₹53,000) |

The wide range for good documents comes from having only 5 of them. On dev, with 11, mine was 0 to 622.

## My recommendation

**Should Meridian put every invoice through Ledgerline next month? Yes, with conditions.** For the first 450 invoices, a person also checks every one by hand, including those Ledgerline marks ready.

### Why yes

It is clearly better than the starter when both use the same model:

| Gemini, same 24 dev documents | Starter, with the fence fix and retries added | Mine |
|---|---|---|
| Problem invoices sent to ready | 8 of 13 | **0 of 13** |
| Good invoices sent to review | 0 of 11 | 0 of 11 |
| Cost per document | ₹0.51 | **₹0.16** |
| Typical response time (p50) | 13.1 s | **4.0 s** |

It also missed none of the 15 problem invoices it had never seen. Meridian runs the starter on Claude Opus, which I didn't test, so the gap in production may be different.

Under the written policy, no labelled document was missed. The first two conditions below fix gaps that Part 1 left open. The other three are there because 15 new invoices are too few to prove it is safe. Two disputed invoices, disp_05 and disp_06, do go to ready because the policy has no rule for them (see `RULINGS.md`).

### The conditions

**Before going live:**

1. **Add a login, so one person can't approve as two** (policy 4.2). Today the API takes the approver's name from the request, so anyone who can reach it can give both approvals a high-value or foreign invoice needs.
2. **Process every existing invoice again, in a fresh database, before anyone approves it.** Invoices the starter already processed keep its routing, and some of them are marked ready although the new checks would send them to review. In the same database, each would be flagged as a duplicate of itself.

**During the first month:**

3. **Check the first 450 invoices fully by hand,** at the start of the month.
4. **Keep a person's approval on every invoice during the first month,** including those under ₹10,000. Policy 4.3 already requires it. This is one click on a ready invoice, not a full check: after the 450, only flagged invoices are checked in detail.
5. **Decide on "no click under ₹10,000" after the first month,** from the result of the 450. It also needs the Finance Controller to change the policy.

### Why 450

I want to be about 95% sure that Ledgerline misses fewer than 5 in 100 problem invoices.

- **59 problem invoices are needed.** If the true miss rate were 5%, the chance of getting 59 right in a row would be under 5% (0.95⁵⁹ ≈ 4.8%).
- **About 450 invoices contain 59 problems.** The AP team's re-check found a problem in 13% of invoices (26 of 200), and 59 ÷ 0.13 ≈ 454.

| Invoices checked by hand | Problems expected | If none are missed, the true miss rate could still be up to | Cost at ₹85 each |
|---|---|---|---|
| 50 | 6 | 39% | ₹4,250 |
| 100 | 13 | 21% | ₹8,500 |
| 230 | 30 | 10% | ₹19,550 |
| **450** | **59** | **5%** | **₹38,250** |
| 2,300 | 299 | 1% | ₹1,95,500 |

### Why this helps

- **It tests Ledgerline on Meridian's real invoices.** So far it has seen 15 new problem documents, all invented, and the true miss rate could still be 18%.
- **It can find misses.** A missed problem sits in the ready pile, so checking only the flagged invoices would never show one.
- **The extra cost is small and paid once.** About 59 of the 450 would be reviewed anyway, so the extra work is about 391 invoices, or ₹33,000. Last quarter's fake bank change cost ₹3.8 lakh.
- **Review stays manageable.** After the 450, the AP team reviews only what Ledgerline flags: about 390 invoices a month (₹33,000) if it flags only real problems, against 3,000 (₹2.55 lakh) if everything is checked by hand.

### How we evaluate the first month

1. The reviewer checks each of the 450 without seeing Ledgerline's answer, so it can't influence them.
2. The two answers are compared, invoice by invoice.
3. We count the problem invoices Ledgerline marked ready, and the good ones it sent to review.

| Result of the 450 | What happens next |
|---|---|
| No problem invoice marked ready | Review only the flagged invoices from then on. Consider "no click under ₹10,000". |
| One or more marked ready | Find the cause, fix it, and check another 450 new invoices by hand. |
| A changed bank account or a duplicate marked ready | Stop, and go back to checking every invoice by hand until it is fixed. |

If the 450 contain fewer than 59 real problems, we keep checking until we reach 59, because that is the number the 5% rests on.

### How this weighs the two mistakes

- **A missed review costs far more than an unneeded one.** ₹3.8 lakh is as much as about 4,470 unneeded reviews at ₹85.
- **Reviewing everything for good is not the answer either.** About ₹2.2 lakh of the ₹2.55 lakh a month would go on good invoices, and it would slow payments that are due within 45 days.
- **Dropping the click under ₹10,000 now is too early.** It would save up to about ₹89,000 a month. But if those invoices have problems as often as the rest, up to 28 bad ones a month could be paid with nobody looking, at the top of today's 18% range.

### What evidence would change my mind

- **Towards a full yes:** no misses among 59 real problem invoices.
- **Towards no:** a changed bank account or a duplicate marked ready, or misses that continue after a fix.

Even with no misses, a 5% rate could still mean about 20 missed problems a month. So removing the approval click should start with the small invoices, where a mistake costs least, and not with all of them at once.
