# How I worked with AI

## Tools and models

- **Claude Code** (VS Code extension, Opus 5.5) for reading the code, writing fixes and tests, running the pipeline, and drafting some documents.
- **A separate Claude Code session** that wrote the 20 held-out test documents. It saw only the policy and a short brief, not the code or the dev documents (`03_test_documents.md`).
- **A separate Claude chat, not logged,** that I used as a helper throughout: it checked my drafts for facts and suggested the prompts I gave the sessions.
- **Ledgerline's own model:** `gemini-3.5-flash-lite`, through the OpenAI-compatible client. The starter used Opus; I switched because Gemini was free to test and costs about ₹0.16 a document at paid prices.

## How I set up context

- No `CLAUDE.md`. Each session started with me pointing Claude at the files it needed: the README part, `AP_POLICY.md`, `STAKEHOLDER_THREAD.md`, `FINDINGS.md`, `submission/evidence`.
- The first session was reading only: how a document goes from file to decision, then the risks. I drafted `FIRST_HOUR.md` with help from another Claude chat (not logged), then asked this session to check it for factual mistakes, without changing it.
- For bigger parts I asked for a plan first and no code ("give me a plan, dont code yet", `02_eval.md`), then approved or changed the steps.
- The held-out documents were written in a separate session, and I told Claude not to open them or change code because of them (`02_eval.md`).
- Live model runs saved the raw replies, so later changes could be checked by replay without new requests.
- One rule went into Claude's memory after it stashed my uncommitted `RULINGS.md` (`05_flags_part4.md`): never `git stash` my files.

## My workflow

- I decided what to fix and in what order; Claude wrote the code and tests, with a failing test first where it could.
- Claude asked before every commit and never pushed unless I said so. Most commits are one change each.
- I checked its output by asking for before/after numbers from replays and live runs, and by challenging claims that didn't add up (see below).
- Decisions stayed with me: the risk ranking, the rulings, the top eight findings and their order, the launch recommendation, the supplier-name behaviour.

**Which files had AI help with wording**

- `FINDINGS.md`: mostly drafted by Claude: the finding write-ups, the open list and the "everything else" lines. I chose and ordered the top eight and the three fixes to ship first.
- `EVAL_REPORT.md`: drafted by Claude, recommendation left blank. I wrote the recommendation with AI help; Claude then checked its numbers and reworded one line I asked about.
- `DECISIONS.md`: the Part 4 section was drafted by Claude with the fallback commit. The stakeholder replies are mine.
- `FIRST_HOUR.md`: drafted with help from another Claude chat (not logged); a Claude Code session then reviewed it for factual mistakes and I made the fixes.
- `RULINGS.md`: the rulings and the reasoning are mine. The helper chat gave me the wording of the flags section and of a few corrected lines. Claude Code first described each dispute without suggesting an answer, then checked my rulings for facts.
- The stakeholder replies and `REFLECTION.md`: my words. The helper chat checked them for facts and length.
- This file's judgements are mine; Claude assembled this file from the logs and git history at my request.
- Commit messages are Claude's, marked with the co-author line.

## Where the AI was wrong

1. **The "two calls" cost claim** (`00_first_hour.md`, around line 269). Claude said the starter's two LLM calls per document helped explain why the cost dashboard didn't match the CTO's bill. I knew both calls were written to `llm_calls`, so I asked how that could create a gap (line 290). Claude agreed it was wrong (line 318): two calls raise the cost but both are logged. The real cause was the price table, 1000× too low, plus calls on failed documents that were never recorded.
2. **The financial-year condition in the duplicate check, which I went along with at first** (`00_first_hour.md`, line 249, and the review at line 433). Claude listed the missing financial-year condition as a weakness of the duplicate check. I wrote it in `FIRST_HOUR.md` as something that lets duplicates through. Claude's own review of my note said the effect was backwards: leaving out the financial year flags more invoices, not fewer. The real gaps were that invoice numbers weren't normalized and vendors were matched by name, not GSTIN. I fixed it before committing the note.
3. **Supplier names in capitals** (`01_part1.md`, lines 380 and 429). After the vendor master was removed from the prompt, nine supplier names came back in capitals. Claude proposed keeping them, citing "as printed" in the output contract. I said no (line 434): those documents also print the normal spelling, and the contract's own example uses it. Claude changed the code to use the normal spelling when it is printed, and the replay went from 374 to 383 of 384 fields (line 478, commit `330ef66`).
4. **test_014, a masking leak that wasn't** (`02_eval.md`, lines 709 to 745). Claude couldn't explain why test_014 failed the masking check and treated it as a possible leak. I checked it myself: the account was hidden properly, and only the spacing differed from the label. Claude confirmed I was right.

## What I deliberately didn't delegate, and why

- **The first-hour note and the risk ranking.** The task asks for my own judgement, and writing it myself was how I learned the system.
- **The rulings on the disputed documents.** They are policy calls for Meridian's finance team. I asked Claude only to describe each dispute, not to suggest an answer.
- **The held-out labels.** Written in a separate session that never saw the code, so my own model couldn't shape its own test.
- **The launch recommendation and the top-eight order.** They depend on what Meridian can accept, which is a judgement, not a calculation.
- **Pushing.** Claude committed only when I said yes, and pushed only when I asked.

## Time

About 8 hours:

- **About 1 h** reading the README, the policy and the stakeholder thread.
- **Setup and first hour:** WSL setup, cloning, and `FIRST_HOUR.md`.
- **Most of the time on Part 1.** While Claude changed the code, I watched what it changed and read the code to check each fix.
- **About 1 h** on the six disputes and my rulings, with the cost fix running in parallel.
- **About 45 min** writing the stakeholder replies.
- **The rest** on the eval, the flags, Part 4, the findings, the reflection and this file.

## Transcripts

All in `ai-logs/`, exported from Claude Code with `/export`:

- `00_first_hour.md`: reading the repo, how a document is processed, the cost question, the review of `FIRST_HOUR.md`.
- `01_part1.md`: Part 1 fixes: upload, bank-account masking, pricing, supplier names, simultaneous uploads. **Partial:** the export doesn't include the start of the session, which covered the routing and checks fixes and the start of the upload fix. Those are in the git history from `4899356` to `851c650`.
- `02_eval.md`: Part 3, the evaluation: plan, baselines, held-out run, report draft.
- `03_test_documents.md`: the separate session that wrote the 20 held-out documents and cross-checked their labels.
- `04_disp.md`: descriptions of the six disputed documents and the factual review of my rulings.
- `05_flags_part4.md`: the two flagged rules, the final live run, the Part 4 fallback, and filling `FINDINGS.md`.
- `06_ai_usage.md`: writing this file and `DECISIONS.md`'s architecture section, and the fixes after review.

Not logged: the helper chat, and the chat that helped draft `FIRST_HOUR.md`.
