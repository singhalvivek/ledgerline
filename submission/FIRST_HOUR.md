# My first hour

_Under about 300 words, in your own words. Commit it on its own, before any commit that touches `backend/` or `frontend/`, and don't edit it afterwards. Save the AI sessions from this stretch in `ai-logs/` with a name starting `00_first_hour`. Being wrong here is fine._

## What I think is going on

The LLM decides routing: it reads the AP policy in its prompt and returns requires_review. The checks in validation.py only save warnings and never change the status, so an invoice can go to ready_for_approval even with a duplicate, a bank change or a bad GSTIN. The checks are also buggy.

## The risks I suspect, most serious first
1. Routing: code checks only warn, and dont make impact on decision and LLM decides the routing. Also a missing requires_review counts as safe.
2. Weak checks: only the IFSC is compared, not the account number; invoice numbers aren't normalized and vendors are matched by name, so the same invoice can be paid twice.
3. Approving again after the threshold creates another payment.
4. Prompt injection: the document text goes into the same prompt that decides routing.
5. Data leak: every vendor's bank account number is sent to the LLM, which the policy forbids.
6. The 94% is inflated: dev_001–003 are prompt examples, failed documents are skipped, and routing isn't measured.
7. Cost is about 1000x too low (per-1K prices labelled per million), and calls for failed documents aren't recorded.

## My plan for the time I have

First I will move routing back into code: the LLM only extracts and the fixed checks decide, each fix with a test. Then mask bank accounts, flag suspicious content, add processing_error, fix pricing and the double payment. Then an honest eval, rulings on all six disputed documents, and for Part 4 option B: a cheaper hosted model with escalation and a fallback for outages, under ₹1.50 per document.
I will leave out fine-tuning (only 24 labelled documents), the call-back workflow (no phone numbers on file) and auto-fixing OCR'd GSTINs (the policy flags invalid ones for review).

## What I would ask Meridian
1. Anita wants invoices under ₹10k approved with no click, but the policy says no automatic approval. Will Sunil change it?
2. Should the AI fix OCR'd GSTINs, or suggest a fix and still send the invoice to review?
3. How many invoices can AP review per day and still pay MSMEs within 45 days?
4. Was the $165 bill for Ledgerline alone?
