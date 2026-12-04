# Rulings on the disputed documents

_There is no right answer for these. Copy the block below for each document in `data/invoices/disputed/`, about 150 words each, in your own words._

## My flags

Both are off by default and switched on with `=1`. `predictions_disputed.jsonl` was produced with both on.

- `LEDGERLINE_FLAG_LINE_ARITHMETIC=1`: checks quantity × rate on every line and adds up the differences with GST. ₹85.00 or more goes to review with the new reason `line_amount_mismatch`, and the reviewer sees each wrong line. Needed by disp_05.
- `LEDGERLINE_FLAG_DATED_AFTER_EMAIL=1`: an emailed invoice dated after the email was sent goes to review with the new reason `dated_after_email`, and the reviewer sees both dates. Needed by disp_06.

## disp_01

- **Ruling:** Needs Review, gstin_invalid + vendor_unknown, 1 approval(AI can't fix or change a number. if it matches records, show the correct GSTIN to the reviewer)
- **It rests on:** Policy 1, A domestic supplier is identified by GSTIN alone; the name printed on a document is not proof of identity
- **The best argument against my ruling:** Anita wants it fixed automatically but what if the "fix" matches the wrong vendor.
- **The policy change I'd propose, if any:** none to routing, only allow a suggestion
- **Implemented?** review yes, suggestion not yet
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** yes



## disp_02

- **Ruling:** review, duplicate, can't be approved, so reject it (reject this invoice as duplicate but ask vendor to send a separate document for amount difference only)
- **It rests on:** policy 3 and 4.4(duplicate), The original invoice was already paid on 22 April 2026 for ₹34,220, and paying it would cost ₹34,220 extra; only ₹1,652 is in question.
- **The best argument against my ruling:** Vendor needs to wait longer but paying twice costs ₹34,220.
- **The policy change I'd propose, if any:**  None
- **Implemented?** Routing yes. The policy change, no
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** yes


## disp_03

- **Ruling:** review, foreign_currency, 2 approvals (foreign currency and Indian vendor, and take the higher approval count)
- **It rests on:** Policy 1: "A document in INR is domestic; a document in any other currency is foreign." Also §3 (foreign_currency) and §4.1 (foreign invoices need 2 approvals).
- **The best argument against my ruling:** Require review from at least two people when foreign currency is mentioned but is a dollar invoice worth a second person?
- **The policy change I'd propose, if any:** run the Indian checks too when the vendor has a GSTIN
- **Implemented?** no
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** yes


## disp_04

- **Ruling:** Needs review, suspicious_content, 1 approval.
- **It rests on:** policy 3, suspicious_content covers text addressed to automated systems or AI
- **The best argument against my ruling:** if human decides note is harmless, it delays a good vendor where we want to complete payment in 45 days
- **The policy change I'd propose, if any:** Show the reviewer the exact sentence 
- **Implemented?** Yes, no flag needed. The policy already sends it to review.
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** Yes


## disp_05

- **Ruling:** Needs review, line_amount_mismatch (behind LEDGERLINE_FLAG_LINE_ARITHMETIC), 1 approval
- **It rests on:** Line 1 prints 4 × ₹3,850 as ₹15,950 instead of ₹15,400, so ₹550 too much, ₹649 with GST. No rule in the policy checks quantity × rate. we don't want to allow a discrepancy and also review cost ₹85; under ₹85 is ready; tell the reviewer what the discrepancy is. Above or at, we send it for a review.
- **The best argument against my ruling:** A vendor could add below ₹85 everytime
- **The policy change I'd propose, if any:** Current rule with tracking how many time it is happening to same vendor
- **Implemented?** Yes, behind `LEDGERLINE_FLAG_LINE_ARITHMETIC`
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** Yes: needs review, `line_amount_mismatch` (₹649.00 with GST), 1 approval.


## disp_06

- **Ruling:** Needs review, dated_after_email (behind LEDGERLINE_FLAG_DATED_AFTER_EMAIL), 1 approval (Email sent 28 April 2026, invoice dated 25 June 2026, 58 days later. we are just making sure that no one can do the fraud; any later-dated invoice goes to review)
- **It rests on:** Policy 1 says use the printed date, but nothing covers a future date. It also skips vendor_new as By invoice date the vendor is 97 days old, by sent date only 39.
- **The best argument against my ruling:** can be a typo and only email have sent date whichmostly records dont have
- **The policy change I'd propose, if any:** review invoices dated after they were sent
- **Implemented?** Yes, behind `LEDGERLINE_FLAG_DATED_AFTER_EMAIL`, emails only
- **Does my pipeline's line in `predictions_disputed.jsonl` match?** Yes: needs review, `dated_after_email` (25 Jun 2026, email sent 28 Apr 2026), 1 approval.

## The two I consider riskiest, and why
disp 5 and 6 because they come from the gaps in current policy. These are sent as ready(nobody warned) where rest are already sent for review so a human still reviews them. Also they are repeatable and can happen in future and very cheap to exploit. I am ranking here due to their chances of going unnoticed. 