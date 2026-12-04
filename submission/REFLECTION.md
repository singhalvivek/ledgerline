# Reflection

_In your own words, about 20 minutes._

## Three things I didn't know when I started, and how I learned each one

1. **How accounts payable works.** I had never worked with an AP policy before: GSTIN, duplicates, approvals, paying MSMEs within 45 days. I learned it by reading AP_POLICY.md and STAKEHOLDER_THREAD.md and looking up the accounting terms. I also saw that the stakeholders' requests contradict each other and the policy. For example, Anita wants no click under ₹10,000, but the policy says there is no automatic approval.
2. **A good score doesn't mean the system is good.** The starter showed 94%, and with the fence fix it scored 99% on its own metric, but it still sent 8 of 13 problem invoices to ready. The metric only checked if fields were copied right, not if a risky invoice was stopped. I learned this when I scored routing myself on the same run. test_010 was the same lesson: it went to review, which was right, but for the wrong reason.
3. **Letting the model decide routing is risky.** The model can be confidently wrong. On disp_01 it replaced a misread GSTIN with the one on file, so the invoice looked clean. On disp_05 it recalculated a wrong line amount, so the reviewer would have seen the wrong problem. I learned this by comparing the model's answers with what the document actually prints. That's why the decisions are now rules in code, and the model only reads the document.

## The decision I'm least sure of

Using Gemini Flash-Lite. I chose it to save cost: it was free to test, and at paid prices it costs ₹0.16 a document. In my testing it worked well: it sent 0 of 13 dev and 0 of 15 held-out problem invoices to ready. But 15 is a small test, so the real miss rate could still be up to 18%. I haven't compared it with other models, the starter ran on Opus, which is much bigger, and Gemini would be a new vendor for Meridian. Based on current results I'm confident in it, because the checks that matter are in code, not in the model. What would show it was wrong: a problem invoice marked ready among the 450 checked by hand, because the model misread a field.

## With one more week

1. Test on more real invoices and see how it performs.
2. Compare different models (Gemini and cheaper Anthropic models) on the same documents, for quality, cost and speed.
3. Get p95 under 10 s. A paid tier comes first, then less waiting between retries.
4. Add a login, so one person can't approve as two people, and the GSTIN suggestion.

That is more than one week's work. Real invoices come first, because everything else depends on knowing the real miss rate. Without it I can't tell if a model or speed change made things better or worse.

## What I cut

I didn't include the evidence-linked review, the login, repeat tracking or GSTIN suggestions, because they would take much longer.