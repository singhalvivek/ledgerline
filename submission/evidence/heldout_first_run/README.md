# First run on documents my version had never seen

2026-12-04, 23:06 to 23:09 IST, `gemini-3.5-flash-lite`, 20 documents, 23 requests, one run. `report.md` and `run.log`
are unedited.

- **Documents and labels** were written in a separate AI chat that saw the policy, the output contract and the
  reference data, but not the code. They were committed (`bdf9c41`) before this run. sha256 over the documents and
  labels: `d6cadf70a7e374d24a02099681103eee5651cbc95bcdbebbdec75b38b4f3fe01`.
- **The code** is commit `2867fdd`, from before these documents existed.
- **What was seen before the run:** file names and counts, and two of our offline tests. Those tests scan every folder
  under `data/invoices`, so they reported that the suspicious-content check fires on test_018, and that a masking test
  fails on test_014. Nothing was changed because of it.

This is the first result and stays as it is. A score after any later fix goes beside it, because from then on these
documents have been seen too.
