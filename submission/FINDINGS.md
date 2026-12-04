# Findings

## The three fixes I would ship first, and why

1.
2.
3.

## My top eight, ranked by business risk

Copy this block for each, numbered F1 to F8, most serious first. For F1 to F3, add the evidence from your own run of the starter and an estimate of what it could cost Meridian in rupees.

### F1: short title

- **Severity:** critical, high, medium or low
- **Why it ranks here:**
- **Where:** files and functions
- **What's wrong:**
- **Impact:** what goes wrong for Meridian, with a dev-set example if you have one
- **How I found it:** reading, running, an eval, or my AI tool (which one, and how did you verify it?)
- **Evidence from my run (F1 to F3):** the document, and what the starter actually produced
- **What it could cost Meridian (F1 to F3):**
- **Fix:** commits
- **Regression test:** test name (it fails before the fix and passes after)
- **Status:** fixed, partly fixed, or not fixed (and why)

## Everything else I found (one line each)

## Found but not fixed

_Notes from the risk 3 work (approvals and payments):_

- The API has no login. `user_id` and the organisation come from the request, so "two different people" holds only if callers are honest.
- A reviewer can't correct an extracted value. A document that failed processing can only be rejected and uploaded again.
- A corrected invoice sent again under the same number after a rejection is flagged `duplicate`, so it can't be approved. The policy's wording ("already exists") has no exception for rejected invoices.
- Double payments already in an existing database are reported in the log at start-up, not cleaned up.

## Things I'm not sure are problems at all
