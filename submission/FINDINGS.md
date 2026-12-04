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

_Notes for risk 3 (approvals and payments), to fix or move up into the ranking:_

- A document that failed processing has no total, so `routing.required_approvals` gives it 1 approval even if the real invoice is ₹5,00,000 or more, or in a foreign currency.
- Credit notes have 0 required approvals, but the approve endpoint (`api.py`, `approve_invoice`) doesn't refuse them: one click approves a credit note and creates a payment.

## Things I'm not sure are problems at all
