
● The upload bug is fixed and retested on a real server. The non-UTF-8 file now
  returns HTTP 200 and is stored as processing_error, needing review. The batch
  and the API share the same code for this now. All 265 tests pass; this fix
  isn't committed yet.

  Plan: stop sending bank account numbers

  What we send today: every call contains all 37 vendor accounts on file,
  because the whole vendor master is in the prompt. It also contains the
  document's own account, and two of those 37 appear again in the prompt's
  examples. Policy §5.1 forbids all of it.

  What changes

  1. Remove the vendor master from the prompt. The code now does all vendor
     matching, so the model doesn't need it. It also can't "correct" a GSTIN to
     one it has never seen.
  2. Replace the three examples with one invented one. They are real dev
     documents, so this also removes the leaked examples Part 3 asks about.
  3. Swap account numbers in the document for placeholders before sending. The
     model sees A/c No.: [ACCOUNT_1]. The code keeps the real number in memory
     and puts it back into the reply.
  4. Add a final guard on the outgoing prompt. If any account on file or any
     9–18 digit number is still there, nothing is sent and the document goes to
     review.

  I'd use placeholders, not the last four digits the policy allows: they reveal
  nothing, and two accounts with the same ending can't be confused.

  How the two checks still work

  Both run on our side, after the real number is back, against the original
  document.

  ┌─────────────────────┬────────────────┬──────────────────────────────────┐
  │        Case         │ Model returns  │              Result              │
  ├─────────────────────┼────────────────┼──────────────────────────────────┤
  │ Same account as on  │ [ACCOUNT_1]    │ Restored, matches, passes        │
  │ file                │                │                                  │
  ├─────────────────────┼────────────────┼──────────────────────────────────┤
  │ New account, same   │ [ACCOUNT_1]    │ Restored, differs:               │
  │ IFSC (dev_024)      │                │ bank_details_changed             │
  ├─────────────────────┼────────────────┼──────────────────────────────────┤
  │ Model leaves the    │ null           │ Printed but not returned:        │
  │ account out         │                │ processing_error                 │
  ├─────────────────────┼────────────────┼──────────────────────────────────┤
  │ Model invents a     │ anything we    │                                  │
  │ number or           │ didn't issue   │ processing_error                 │
  │ placeholder         │                │                                  │
  ├─────────────────────┼────────────────┼──────────────────────────────────┤
  │ Document shows an   │                │ Any labelled account that isn't  │
  │ old and a new       │ one of them    │ on file: bank_details_changed    │
  │ account             │                │                                  │
  └─────────────────────┴────────────────┴──────────────────────────────────┘

  The last row is new. Today, if the model picks the old account, the check
  passes.

  Finding the accounts

  - Any unbroken run of 9–18 digits. This finds all 23 labelled dev accounts. It
    also hides the e-invoice acknowledgement numbers in three files, which we
    don't use. Placeholders are restored in every field, so a long invoice
    number would survive.
  - Digits with spaces or dashes after a label such as "A/c No.", plus every
    account on file in any spacing.

  What it can miss: an account that OCR has garbled with letters (5O2000…), or
  an unlabelled one split by spaces that isn't on file. I'd mask anything
  number-like after an account label, but I can't promise zero for the Data
  Protection Officer.

  Testing and cost

  - Tests will capture the outgoing prompt for all 30 documents and check that
    no account is in it. They need no requests.
  - The prompt changes, so the old replies can't be replayed. I need one live
    run, about 30 requests plus retries. You're at roughly 313 of 500.

  Questions for you

  1. Are you happy with placeholders, and with removing the vendor master and
     the real examples? Removing the examples could change extraction quality,
     and the live run would show it.
  2. Should the policy text stay in the prompt for now? I'd keep it, so this run
     changes fewer things at once. Trimming it later would save more tokens,
     but Ravi's email argues for keeping it, so it deserves its own decision.
  3. Shall I commit the upload fix on its own?

> yes to all three, go ahead with the plan. commit the upload fix on its own.

  for the vendor account details, check that it works for all kinds of account
  numbers, as per policy 5.1.

  do the live run after the tests pass, save the replies, and show me before
  and after. then fix the pricing.
  ⎿  Read C:\Users\vivek\AppData\Local\Temp\claude\s\799094845399\scratchpad\lea
     kprobe.py (48 lines)
  ⎿  Read
     C:\Users\vivek\AppData\Local\Temp\claude\s\799094845399\scratchpad\r2_18.py
     (51 lines)
  ⎿  Read submission\evidence\before_risk2\README.md (43 lines)
  ⎿  Read backend\tests\test_replay.py (72 lines)
  ⎿  Read backend\tests\test_extraction.py (49 lines)

● Committing the upload fix first, then re-reading the code I'm about to change.

  Searched for 2 patterns, listed 1 directory, ran 4 shell commands, did not run 1 other call (ctrl+o to expand)
  ⎿  $ cd /e/Moring_Hiring_Test && cat data/invoices/dev/dev_006.* data/invoices/dev/dev_014.* data/invoices/dev/dev_021.* | head -230; sed -n 60,160p backend/ledgerline/db.py; sed -n 1,110p backend/ledgerline/api.py; cat .env.example; grep -v KEY .env
  ⎿  1 action blocked by auto mode
     │ Auto mode: [Unauthorized Access]

● That was refused because I included .env. I don't need it, so I'm leaving it
  out.

  Ran 1 shell command (ctrl+o to expand)

● Now the tests. They capture what is actually sent to the provider, so they run
  against the old code too.

● Write(backend\tests\test_masking.py)
  ⎿  Wrote 257 lines to backend\tests\test_masking.py
      1 """Policy §5.1: bank account numbers never leave for the LLM prov
        ider, however they are written.
      2
      3 Most tests look at the exact text a client was asked to send, so
        they don't depend on how the masking works.
      4 """
      5 import base64
      6 import json
      7 import re
      8 import unicodedata
     … +249 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

● The new tests fail on the old code, as they should. My test numbers like
  123456 also appear in the policy text itself, so I'm changing them and writing
  the code.

● Write(backend\ledgerline\masking.py)
  ⎿  Wrote 292 lines to backend\ledgerline\masking.py
      1 """Keep bank account numbers away from the LLM provider (policy §
        5.1).
      2
      3 Every account in the document is swapped for a placeholder such a
        s [ACCOUNT_1] before the prompt is sent, and
      4 swapped back in the reply. The real number never leaves, and the
        checks still compare the real number.
      5
      6 When in doubt, mask: a placeholder around an ordinary number cost
        s nothing, because it is swapped back in
     … +286 lines (ctrl+o to expand)

  Ran 2 shell commands · 1 failed (ctrl+o to expand)

● Two failures remain, both in my own tests rather than the masking: the policy
  prints a digit run that trips the "no 9-digit run" check, and two older tests
  now get bank_details_changed. I'll fix those, then try formats I didn't
  anticipate. · summary

  Ran 1 shell command (ctrl+o to expand)

● Nine-plus-digit numbers were getting through unmasked, but account numbers
  split by spaces, labels like "Ac/No" and खाता, short accounts in tables, and
  trailing labels now slipped past, so I'm widening the masking rules. · summary

  Ran 1 shell command (ctrl+o to expand)

● The heredoc collapsed the backslashes and nothing was applied (the script
  stops at the first mismatch). Rewriting that script with the Write tool.

  Made 1 scratchpad edit +92, ran 1 shell command (ctrl+o to expand)

● Leaks are down from 17,693 to 50 of 55,440, and those 50 are all six-digit
  accounts glued to their label. The wider rules now hide something extra in
  four of our documents, so I'm checking what.

  Ran 1 shell command (ctrl+o to expand)

● The invoice number is being caught by the bank-word filter because of a nearby
  email address, so I'm tightening that rule rather than swapping the value
  back. · summary

  Made 1 scratchpad edit +11, ran 1 shell command (ctrl+o to expand)

● All 604 tests pass and 10 of 55,440 generated cases still leak; since I tuned
  the rules on those formats, I'll check them against fresh ones before spending
  more requests. · summary

  Ran 1 shell command (ctrl+o to expand)

● On the untuned formats, unbroken numbers of nine or more digits never leaked
  (0 of 3,000), but split or short numbers under unusual labels still do. I'm
  adding the sensible labels and then running it live. · summary

  Made 1 scratchpad edit +21, ran 1 shell command (ctrl+o to expand)

● All 608 tests pass. Starting the live run: 30 documents, one request each, and
  it stops by itself if 503 retries pile up.

  Ran 1 shell command (ctrl+o to expand)

● All 30 documents went through in 34 requests, 4 of them 503 retries. I'm
  replaying the earlier replies through the last commit to get a fair baseline,
  scored the same way. · summary

  Ran 1 shell command (ctrl+o to expand)
● Web Search("Gemini API pricing gemini-3.5-flash-lite input output price per 1M
            tokens")
  ⎿  Did 1 search in 5s

● The routing result matches on both sides; the only difference is supplier
  names, which the old prompt let the model tidy from the vendor master. I'm now
  checking each price at its source, since scaling the table won't help if the
  figures are wrong. · summary

● Skill(claude-api)
  ⎿  Loaded skill · 1 tool allowed

● web-fetch(Read official pricing pages)
  ⎿  Error: Agent type 'web-fetch' has been denied by permission rule
     'Agent(web-fetch)' from command.

  Ran 1 shell command (ctrl+o to expand)

● Anthropic's current prices match the table once multiplied by 1,000. I'm
  checking the older Claude models, Google and OpenAI on their own pages.

● Fetch(https://ai.google.dev/gemini-api/docs/pricing)
  ⎿  Received 723 bytes (301 Moved Permanently)

● Fetch(https://platform.claude.com/docs/en/about-claude/pricing)
  ⎿  Received 40.6KB (200 OK)

● Fetch(https://platform.openai.com/docs/models/gpt-4o-mini)
  ⎿  Received 617 bytes (301 Moved Permanently)

  Ran 1 shell command (ctrl+o to expand)

● Fetch(https://aistudio.google.com/docs/pricing)
  ⎿  Received 109.2KB (200 OK)

● Fetch(https://developers.openai.com/api/docs/models/gpt-4o-mini)
  ⎿  Received 3.5KB (200 OK)

  Ran 1 shell command (ctrl+o to expand)

● All prices are confirmed at source: the existing rows are 1,000 times too low
  and Gemini was missing. I'm fixing that in the same change, along with
  unpriced models showing ₹0, replies without text losing their token counts,
  and stale stored costs. · summary

● Write(backend\tests\test_pricing.py)
  ⎿  Wrote 117 lines to backend\tests\test_pricing.py
       1 """The cost shown must match the provider's bill. The starter's
         was 1,000 times too low (docs/STAKEHOLDER_THREAD.md)."""
       2 import json
       3 import sqlite3
       4
       5 import httpx
       6 import pytest
       7 from fastapi.testclient import TestClient
       8
       9 from ledgerline import db
     … +108 lines (ctrl+o to expand)

● Write(backend\ledgerline\llm\pricing.py)
  ⎿  Added 35 lines, removed 11 lines
       1  """Token pricing for the cost dashboard and the llm_calls table
          ."""
       2  from __future__ import annotations
       3 
       4 -# USD per million tokens: (input, output). From the providers' 
         -pricing pages.                                                 
       5 -# Last updated Oct 2026 (RK) when we moved to the 5.5 models.  
       4 +import logging                                                 
       5 +import os                                                      
       6 +                                                               
       7 +logger = logging.getLogger(__name__)                           
       8 +                                                               
       9 +# USD per million tokens: (input, output), standard rates. Chec
         +ked on the providers' own pages on 2026-12-04:                 
      10 +#   https://platform.claude.com/docs/en/about-claude/pricing   
      11 +#   https://aistudio.google.com/docs/pricing                   
         +   (output includes thinking tokens)                           
      12 +#   https://developers.openai.com/api/docs/models/gpt-4o-mini  
      13 +# Until then this table held prices per *thousand* tokens, so e
         +very cost was 1,000 times too low.                             
      14  USD_PER_MTOK: dict[str, tuple[float, float]] = {
       7 -    "claude-opus-5-5": (0.004, 0.020),                         
       8 -    "claude-sonnet-5-5": (0.002, 0.010),                       
       9 -    "claude-haiku-5-5": (0.0001, 0.0005),                      
      10 -    "claude-opus-4-5": (0.005, 0.025),                         
      11 -    "claude-sonnet-4-5": (0.003, 0.015),                       
      12 -    "gpt-4o-mini": (0.00015, 0.0006),                          
      15 +    "claude-opus-5-5": (4.00, 20.00),                          
      16 +    "claude-sonnet-5-5": (2.00, 10.00),                        
      17 +    "claude-haiku-5-5": (0.10, 0.50),  # prompts up to 100,000 
         +tokens; ours are about 3,000                                   
      18 +    "claude-opus-4-5": (5.00, 25.00),                          
      19 +    "claude-sonnet-4-5": (3.00, 15.00),                        
      20 +    "gpt-4o-mini": (0.15, 0.60),                               
      21 +    "gemini-3.5-flash-lite": (0.30, 2.50),                     
      22 +    "fake": (0.0, 0.0),                                        
      23  }
      24 
      25 
      16 -def cost_usd(model: str, input_tokens: int, output_tokens: int)
         - -> float:                                                     
      17 -    input_price, output_price = USD_PER_MTOK.get(model, (0.0, 0
         -.0))                                                           
      18 -    return (input_tokens * input_price + output_tokens * output
         -_price) / 1_000_000                                            
      26 +def _price(model: str) -> tuple[float, float] | None:          
      27 +    if model in USD_PER_MTOK:                                  
      28 +        return USD_PER_MTOK[model]                             
      29 +    setting = os.getenv("LLM_USD_PER_MTOK", "").strip()  # "inp
         +ut,output", for a model that isn't listed                      
      30 +    if not setting:                                            
      31 +        return None                                            
      32 +    input_price, output_price = (float(part) for part in settin
         +g.split(","))                                                  
      33 +    return input_price, output_price                           
      34 +                                                               
      35 +                                                               
      36 +def cost_usd(model: str, input_tokens: int, output_tokens: int)
         + -> float | None:                                              
      37 +    """None when the model's price isn't known. An unknown cost
         + must never look like a free one."""                           
      38 +    price = _price(model)                                      
      39 +    if price is None:                                          
      40 +        logger.warning("[no price] %s isn't in llm/pricing.py: 
         +add it, or set LLM_USD_PER_MTOK=input,output", model)          
      41 +        return None                                            
      42 +    return (input_tokens * price[0] + output_tokens * price[1])
         + / 1_000_000                                                   

  Made 1 scratchpad edit +58, ran 2 shell commands (ctrl+o to expand)

● All 625 tests pass. At the correct prices, the starter's two-call design on
  Opus comes to about $159 for 2,400 documents, close to the $165 bill. Last
  step: the evidence note and README lines.

  Ran 1 shell command (ctrl+o to expand)

● The upload fix is committed (851c650). Bank accounts are no longer sent to the
  LLM, and the pricing is fixed. Both are ready for you to look at but not
  committed. All 625 tests pass.

  Before and after

  The live run on Gemini wrote all 30 documents in 34 requests, four of them 503
  retries. With one extra check on token counts, you're at roughly 348 of 500
  today. "Before" is the earlier run's replies replayed through the last commit.

  ┌────────────────────────────────────────┬───────────────┬───────────────┐
  │                                        │    Before     │     After     │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Vendor accounts on file in every       │ 37            │ 0             │
  │ prompt                                 │               │               │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Documents whose own account was sent   │ 29 of 30      │ 0 of 30       │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Missed / false reviews                 │ 0/13, 0/11    │ 0/13, 0/11    │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Caught by code                         │ 13/13         │ 13/13         │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Fields exactly matching the labels     │ 382/384       │ 374/384       │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Input tokens per document              │ 7,388         │ 2,943         │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Cost per document                      │ ₹0.28         │ ₹0.16         │
  ├────────────────────────────────────────┼───────────────┼───────────────┤
  │ Response time, p50 / p95               │ 5.4 s / 13.6  │ 7.6 s / 20.6  │
  │                                        │ s             │ s             │
  └────────────────────────────────────────┴───────────────┴───────────────┘

  - Field drop: nine supplier names now come back in capitals, as printed.
    Before, the model copied the tidier spelling from the vendor master. No
    GSTIN, account, date or amount is wrong.
  - Response time: p95 is over the CTO's 10-second target in both runs. Gemini
    was returning 503s and retry waits are included, so I can't say the change
    made it slower.

  All kinds of account numbers

  I tested spaces, dashes, lengths from 6 to 22 digits, tables, UPI, IBAN, Hindi
  digits and labels, OCR mistakes and encoded text.
  - Always hidden: any unbroken number of 9 or more digits, and any account on
    file in any spacing.
  - Final check: if a long number or an account on file is still in the prompt,
    nothing is sent and the document goes to review.
  - Can still get through: an account not on file that is short or split up,
    with no bank word near it. In generated tests, 10 of 55,440 leaked on
    formats I tuned for. On 16,000 in fresh formats, 2,700 leaked at first and
    250 after I added the missing labels. So don't promise the Data Protection
    Officer zero.

  If a document labels any account that isn't on file, it now gets
  bank_details_changed, even if the model returns the old one. Two older test
  cases changed because of this.

  Pricing

  - The $165 bill is right and the ₹15 dashboard is wrong. Prices were per
    thousand tokens but divided by a million, so costs were 1,000 times too low.
    ₹15 should be about ₹15,000, or $170.
  - Cross-check: the starter's two calls per document at Opus prices come to
    about $159 for 2,400 documents. That uses Gemini's token counts, so it's
    approximate.
  - Prices checked: I confirmed each one on the Anthropic
    (https://platform.claude.com/docs/en/about-claude/pricing), Google
    (https://aistudio.google.com/docs/pricing) and OpenAI
    (https://developers.openai.com/api/docs/models/gpt-4o-mini) pages, and added
    Gemini, which was counted as free.
  - Unknown models now show no cost instead of ₹0.
  - Old costs in an existing database are corrected once, the first time it's
    opened.

  The results and limits are in masked_accounts/README.md
  (submission/evidence/masked_accounts/README.md).

  Questions for you

  1. Shall I commit these as two commits? One for masking with its evidence, one
     for pricing.
  2. Are you fine with supplier names as printed, in capitals? I'd keep them,
     because the output contract says "As printed". The catch is that a
     case-sensitive comparison with the labels would count them as wrong.

> yes, two commits.
  for supplier names, no: the normal spelling is also printed in those
  documents, and the output contract example uses it. can the code use that
  version when it's printed? check with replay.

  the saved predictions in masked_accounts show cost_inr 0, but your table says
  ₹0.16. can you fix the files?

  then stop part 1 there. list what's still open in FINDINGS.md.

● Making the two commits first. The corrected cost_inr files go with pricing,
  because that's the change that makes them right. I'll regenerate them by
  replay, so no new requests.

  Ran 1 shell command (ctrl+o to expand)
  ⎿  1 agent type available

● Regenerating changed only cost_inr: the average is ₹0.1624, matching the
  table. Committing pricing, then reading the code paths I want to list as open,
  so each entry is checked and not recalled.

  Ran 1 shell command (ctrl+o to expand)

● Both are committed. Now the supplier name: test first, then the change. I'm
  also running quick checks on three things I suspect are still open.

  Made 1 scratchpad edit +52, ran 2 shell commands (ctrl+o to expand)
● The replay gives 383 of 384 fields. All three suspicions are confirmed too.
  The new tests need an import, so I'll fix that and rerun them against the old
  code for a genuine failure first.

  Ran 1 shell command (ctrl+o to expand)

● 634 tests pass. Now the open list in FINDINGS.md, and a line in the evidence
  note about names.

  Ran 2 shell commands (ctrl+o to expand)

● Both commits are made, the cost files are fixed, and supplier names now come
  out in normal spelling. Part 1 stops here. All 634 tests pass, and none of
  this used new Gemini requests.

  Commits: c607ef7 (bank accounts) and 2a294dd (pricing). The supplier name fix
  and FINDINGS.md are not committed yet.

  Supplier names: when the model returns a name in capitals, the code looks for
  the same name in normal spelling elsewhere in the document, such as "for
  Sitara Industrial Supplies Pvt. Ltd.". If only capitals are printed, it keeps
  them. It never uses the vendor master.

  ┌────────────────────────────────────┬────────────┬────────────┐
  │    Replay of the last live run     │   Before   │   After    │
  ├────────────────────────────────────┼────────────┼────────────┤
  │ Missed / false reviews             │ 0/13, 0/11 │ 0/13, 0/11 │
  ├────────────────────────────────────┼────────────┼────────────┤
  │ Caught by code                     │ 13/13      │ 13/13      │
  ├────────────────────────────────────┼────────────┼────────────┤
  │ Fields exactly matching the labels │ 374/384    │ 383/384    │
  └────────────────────────────────────┴────────────┴────────────┘

  The one left is dev_015's invoice number. It's printed as SIS / 26-27 / 0018,
  but the label has no spaces.

  Cost files: I rewrote both saved prediction files by replaying the same
  replies at the corrected prices. Only cost_inr changed, and it averages
  ₹0.1624 per document, which matches the ₹0.16 in my table. These files still
  show names in capitals, because they record the run before the name fix; the
  README beside them says so.

  Still open: FINDINGS.md (submission/FINDINGS.md) now lists 19 items under
  "Found but not fixed". Your top eight and top three are still blank, since the
  ranking is your judgement. Three items are new, and I confirmed each by
  running it:
  - Simultaneous uploads: two copies of the same invoice uploaded at the same
    moment both come out ready, so both could be paid. It takes two processes
    running at once, but this is the one I'd fix first.
  - API freezes during an upload: nothing else gets an answer until the model
    replies. This may be part of why the Approve button "is slow".
  - Ignored files: the batch command skips other file types without saying so,
    including .TXT in capitals.

  Also, invoices the starter already marked ready keep that status until they're
  processed again in a fresh database.

  Shall I commit the rest as two commits? One for the supplier name fix with its
  README note, and one for FINDINGS.md.

> yes, two commits. then fix the simultaneous uploads one if two can be added
  at same time

  Ran 1 shell command (ctrl+o to expand)

● The race test now passes after the fix, but it deletes rows without committing
  and leaves a transaction open. I'm adding the commit there and crossing the
  fixed item off the open list. · summary

  Ran 1 shell command (ctrl+o to expand)

● Yes, two copies could get in at the same time, and that's now fixed: the
  second copy is flagged duplicate, so it can't be approved. The fix is not
  committed yet. The two commits you approved are in: 330ef66 (supplier names)
  and 4f0367e (FINDINGS.md).

  - Cause: each copy was checked for duplicates before the other one was saved,
    so neither saw the other.
  - Fix: checking and saving are now one locked step in pipeline.py
    (backend/ledgerline/pipeline.py). The lock starts only after the model has
    replied, so nobody waits on Gemini.
  - Test: two copies of dev_001 go through separate database connections, with
    both model replies arriving together. Before the fix both came out ready;
    now one is ready and one is duplicate. It passed on five repeat runs too.
  - If a check crashes: a second test confirms the document still goes to review
    and the database isn't left locked.

  All 636 tests pass. The replay is unchanged: missed 0/13, false 0/11, caught
  by code 13/13. No Gemini requests were used.

  I also added a missing database commit to one older masking test, because the
  new lock exposed it. FINDINGS.md now lists 18 open items.

  This only works within one database. The batch command uses a fresh temporary
  database unless you pass --db, so it won't notice an invoice that was uploaded
  through the API. The policy only asks for duplicates to be checked against
  paid invoices and the same batch, so I left that alone.

  Shall I commit this as one commit?

> yes

  Ran 1 shell command (ctrl+o to expand)

● Committed as 2867fdd. The working tree is clean, and I haven't pushed
  anything.

  Part 1's code is done. These parts are left:
  - Your top eight in FINDINGS.md: the ranking is your call. I can draft the
    evidence for the top three from the saved starter runs.
  - Part 2, rulings: you said you'd rule on disp_05 and disp_06 yourself. Once
    you have, I can add the flags and tests.
  - Part 3, evaluation: a script that scores routing, cost and response time,
    with the starter's numbers next to yours. Re-scoring the starter without its
    leaked examples may need some live requests.
  - Part 4, option B: a cheaper model with escalation, and a fallback for
    outages. This also covers the response time, which is over the CTO's 10
    seconds.
  - Written parts: the stakeholder replies in DECISIONS.md and REFLECTION.md
    need to be in your own words. AI_USAGE.md, the AI session logs and the final
    prediction files are also left.

  I'd do Part 3 next, because Part 4 and the stakeholder replies both need its
  numbers. Shall I plan it and show you before coding?