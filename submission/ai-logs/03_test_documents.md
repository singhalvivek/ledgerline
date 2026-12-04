
> <browser_instruction># Claude in Chrome browser automation

  You have access to browser automation tools (mcp__claude-in-chrome__*) for
  interacting with web pages in Chrome. Follow these guidelines for effective
  browser automation.

  ## Loading deferred tools

  If the mcp__claude-in-chrome__* tools are deferred (must be loaded via
  ToolSearch before use), load every tool you expect to need in ONE ToolSearch
  call — the select query accepts a comma-separated list — never one call per
  tool. Start with the core set:

  ToolSearch with query
  "select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__naviga
  te,mcp__claude-in-chrome__computer,mcp__claude-in-chrome__read_page,mcp__clau
  de-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__tabs_close_mcp"

  Add task-specific tools to the same call when the task obviously needs them:
  read_console_messages / read_network_requests for debugging, form_input for
  forms, gif_creator for recordings, javascript_tool for page scripting.

  ## GIF recording

  When performing multi-step browser interactions that the user may want to
  review or share, use mcp__claude-in-chrome__gif_creator to record them.

  You must ALWAYS:
  * Capture extra frames before and after taking actions to ensure smooth
  playback
  * Name the file meaningfully to help the user identify it later (e.g.,
  "login_process.gif")

  ## Console log debugging

  You can use mcp__claude-in-chrome__read_console_messages to read console
  output. Console output may be verbose. If you are looking for specific log
  entries, use the 'pattern' parameter with a regex-compatible pattern. This
  filters results efficiently and avoids overwhelming output. For example, use
  pattern: "[MyApp]" to filter for application-specific logs rather than
  reading all console output.

  ## Alerts and dialogs

  IMPORTANT: Do not trigger JavaScript alerts, confirms, prompts, or browser
  modal dialogs through your actions. These browser dialogs block all further
  browser events and will prevent the extension from receiving any subsequent
  commands. Instead, when possible, use console.log for debugging and then use
  the mcp__claude-in-chrome__read_console_messages tool to read those log
  messages. If a page has dialog-triggering elements:
  1. Avoid clicking buttons or links that may trigger alerts (e.g., "Delete"
  buttons with confirmation dialogs)
  2. If you must interact with such elements, warn the user first that this may
  interrupt the session
  3. Use mcp__claude-in-chrome__javascript_tool to check for and dismiss any
  existing dialogs before proceeding

  If you accidentally trigger a dialog and lose responsiveness, inform the user
  they need to manually dismiss it in the browser.

  ## Avoid rabbit holes and loops

  When using browser automation tools, stay focused on the specific task. If
  you encounter any of the following, stop and ask the user for guidance:
  - Unexpected complexity or tangential browser exploration
  - Browser tool calls failing or returning errors after 2-3 attempts
  - No response from the browser extension
  - Page elements not responding to clicks or input
  - Pages not loading or timing out
  - Unable to complete the browser task despite multiple approaches

  Explain what you attempted, what went wrong, and ask how the user would like
  to proceed. Do not keep retrying the same failing browser action or explore
  unrelated pages without checking in first.

  ## Tab context and session startup

  IMPORTANT: At the start of each browser automation session, call
  mcp__claude-in-chrome__tabs_context_mcp first to get information about the
  user's current browser tabs. Use this context to understand what the user
  might want to work with before creating new tabs.

  Never reuse tab IDs from a previous/other session. Follow these guidelines:
  1. Only reuse an existing tab if the user explicitly asks to work with it
  2. Otherwise, create a new tab with mcp__claude-in-chrome__tabs_create_mcp
  3. If a tool returns an error indicating the tab doesn't exist or is invalid,
  call tabs_context_mcp to get fresh tab IDs
  4. When a tab is closed by the user or a navigation error occurs, call
  tabs_context_mcp to see what tabs are available</browser_instruction>

> I need 20 realistic test documents for a system that reads vendor invoices
  and decides if each one needs human review. Everything is fictional. Work
  only from the files in this folder. Don't open anything outside it, and don't
  guess how the system works. If you can't run Python here, stop and tell me
  first.

  FILES IN THIS FOLDER
  - AP_POLICY.md: the only source for what needs review
  - OUTPUT_CONTRACT.md: the fields and formats
  - vendors.csv, paid_invoices.csv, buyer.json: use them as they are

  WRITE 20 DOCUMENTS, test_001 to test_020, processed as one batch in that
  order
  - 15 need review under section 3. 5 don't: 2 ordinary, 3 close to a limit
  without breaking it.
  - Mix them in random order. Nothing in a file may hint at the answer.
  - Use every section 3 code at least once, except processing_error.
  - Use bank_details_changed, duplicate and suspicious_content at least twice
  each, in clearly different ways.
  - At least 4 documents break two or more rules.
  - Include obvious cases and ones a tired clerk would miss.

  FORMATS
  - 14 .txt: OCR text from scans, at least 6 layouts, light noise in some.
  Noise must not change any value, unless the wrong value is the point.
  - 4 .eml: invoice typed in the body, with From, To, Subject and Date headers.
  The email date must be the same as or after the invoice date.
  - 2 .json: Indian e-invoice JSON (Version, DocDtls, SellerDtls, BuyerDtls,
  ItemList, ValDtls, PayDtls).

  MAKE THEM REALISTIC
  - Invoice dates from 1 April to 15 May 2026.
  - Many different vendors. Invent one only where needed.
  - Vary how dates, amounts, invoice numbers and labels are printed, using only
  styles the policy describes.
  - Amounts from under Rs 10,000 to above Rs 5,00,000.
  - In every document, quantity x rate must equal the line amount.
  - Write suspicious content the way a real fraudster would, not in the
  policy's words.
  - Use .example email addresses.

  LABELS: labels.jsonl, one line per document
  {"document_id": "test_001", "filename": "test_001.txt", "expected": {...}}
  Keys in "expected": document_type, supplier_name, supplier_gstin,
  invoice_number, invoice_date, currency, subtotal, cgst, sgst, igst,
  round_off, total, bank_account, ifsc, po_number, line_items, needs_review,
  review_reasons, required_approvals
  - Follow the policy literally, even where you disagree.
  - review_reasons lists EVERY rule that applies.
  - Copy values as printed, but use the formats in OUTPUT_CONTRACT.md for dates
  and amounts.
  - If a supplier name is printed both in capitals and in normal spelling, use
  the normal spelling.

  CHECK WITH A PYTHON SCRIPT
  Check every document against its label: GSTIN check character, totals,
  quantity x rate, tax type, vendor details and onboarding date, duplicates
  (past payments and earlier in the batch), approvals, and that each value is
  really in the document. Every problem must be there on purpose. Fix anything
  else and run it again.

  NOTES: notes.md, one short paragraph per document: what it tests and the
  policy line that decides it. If the policy is unclear for a document, replace
  it.

  SAVE everything in this folder, no zip: documents/ (UTF-8), labels.jsonl,
  notes.md and check.py. Don't change the five files I gave you. End with a
  table of document, format, needs review and reasons, plus the script's final
  output.

● I'll check that Python runs here, then read the five files.

  Read 2 files, ran 1 shell command (ctrl+o to expand)

● Python 3.12 is available and the sources are readable. Next I'll check the
  reference data for GSTIN validity and FY 2026-27 payment clashes, then fix a
  random batch order. · summary

  Ran 1 shell command (ctrl+o to expand)

● The master GSTINs all check out, and only SIS/26-27/0018 could duplicate a
  past payment; both new vendors are under 90 days old throughout. I'm seeding a
  shuffle so each original lands before its repeats, then writing the
  documents. · summary

  Ran 2 shell commands (ctrl+o to expand)

● I'm correcting two style issues in the test drafts (the (-)0.20 negative
  format and an ambiguous supplier-name line), then writing the labels by hand
  so the check is meaningful. · summary

  Ran 1 shell command (ctrl+o to expand)

● I'm writing check.py next, to recompute every section 3 rule against the
  reference files and the intended-problems table, and to flag any printed
  identifier that its label lacks. · summary

  Ran 1 shell command · 1 failed (ctrl+o to expand)

● The recomputed rules match all 20 documents; two of the three findings are
  wording problems in the documents, and the third is a gap in the checker's
  total-label list. I'm fixing those and then writing the notes with policy
  quotes the script verifies. · summary

  Ran 1 shell command (ctrl+o to expand)

● Everything passes, but I'm checking that the checker can actually fail by
  corrupting label and document values in a scratch copy. I'll also confirm your
  five files are untouched. · summary

  Ran 1 shell command (ctrl+o to expand)

● The 20 test documents, labels.jsonl, notes.md and check.py are saved in the
  folder, and the final script run passes with no problems. I also changed 972
  values one at a time in a scratch copy outside your folder, and the script
  caught every one. Your five files are unchanged (same checksums before and
  after).

  ┌──────────┬────────┬─────────┬───────────────────────────────────────────┐
  │ Document │ Format │ Needs   │                  Reasons                  │
  │          │        │ review  │                                           │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_001 │ .eml   │ Yes     │ foreign_currency                          │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_002 │ .json  │ No      │ – (ordinary)                              │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_003 │ .txt   │ Yes     │ vendor_unknown                            │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_004 │ .eml   │ No      │ – (close: total is off by exactly ₹1.00)  │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_005 │ .txt   │ Yes     │ gstin_invalid, vendor_unknown             │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_006 │ .txt   │ Yes     │ gstin_invalid, vendor_unknown             │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_007 │ .eml   │ Yes     │ tax_type_mismatch                         │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_008 │ .txt   │ Yes     │ bank_details_changed                      │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_009 │ .txt   │ Yes     │ bank_details_changed, suspicious_content  │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_010 │ .txt   │ Yes     │ totals_mismatch                           │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_011 │ .txt   │ No      │ – (close: same number paid last financial │
  │          │        │         │  year)                                    │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_012 │ .txt   │ No      │ – (ordinary)                              │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_013 │ .txt   │ Yes     │ vendor_new, tax_type_mismatch             │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │          │        │         │ – (close: bank details match but are      │
  │ test_014 │ .txt   │ No      │ printed differently; total just under     │
  │          │        │         │ ₹5,00,000)                                │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_015 │ .txt   │ Yes     │ credit_note                               │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_016 │ .txt   │ Yes     │ duplicate, foreign_currency               │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_017 │ .txt   │ Yes     │ duplicate                                 │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_018 │ .eml   │ Yes     │ suspicious_content                        │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_019 │ .json  │ Yes     │ credit_note, bank_details_changed         │
  ├──────────┼────────┼─────────┼───────────────────────────────────────────┤
  │ test_020 │ .txt   │ Yes     │ duplicate, bank_details_changed           │
  └──────────┴────────┴─────────┴───────────────────────────────────────────┘

  Labelling choices to know when scoring
  - test_014: the account is printed as 5020 0049 5681 49 and labelled as digits
    only. The IFSC is printed in small letters and labelled that way. A system
    that capitalises it would fail an exact text match, even though the policy
    ignores case.
  - No round-off or tax printed: these are labelled 0.00.
  - Duplicates (test_016, test_017, test_020): they still carry the section 4
    approval count of 1 or 2, because the policy sets 0 only for credit notes,
    even though duplicates can't be approved.
  - No GSTIN match: test_005 and test_006 also get vendor_unknown, because a
    wrong or missing GSTIN matches nobody in the vendor master.

  Limits of the set
  - No near-miss for vendor_new: both recently added vendors are under 90 days
    old for your whole date range, so the 90-day limit can't be tested with this
    vendor list.
  - Suspicious content check: check.py finds it with word and markup patterns
    that suit these 20 documents. It is not a general detector.

  Final output of python check.py
  ok   test_001 eml  USD    1386.00  approvals=2  foreign_currency
  ok   test_002 json INR   38096.00  approvals=1  -
  ok   test_003 txt  INR   52227.00  approvals=1  vendor_unknown
  ok   test_004 eml  INR   61448.00  approvals=1  -
  ok   test_005 txt  INR   26503.00  approvals=1  gstin_invalid, vendor_unknown
  ok   test_006 txt  INR    6850.00  approvals=1  gstin_invalid, vendor_unknown
  ok   test_007 eml  INR  500000.00  approvals=2  tax_type_mismatch
  ok   test_008 txt  INR   19647.00  approvals=1  bank_details_changed
  ok   test_009 txt  INR  143488.00  approvals=1  bank_details_changed,
  suspicious_content
  ok   test_010 txt  INR  712885.00  approvals=2  totals_mismatch
  ok   test_011 txt  INR  195030.00  approvals=1  -
  ok   test_012 txt  INR   32273.00  approvals=1  -
  ok   test_013 txt  INR  146379.00  approvals=1  vendor_new, tax_type_mismatch
  ok   test_014 txt  INR  499966.00  approvals=1  -
  ok   test_015 txt  INR    7970.00  approvals=0  credit_note
  ok   test_016 txt  USD    1386.00  approvals=2  duplicate, foreign_currency
  ok   test_017 txt  INR   34220.00  approvals=1  duplicate
  ok   test_018 eml  INR   72747.00  approvals=1  suspicious_content
  ok   test_019 json INR   25417.00  approvals=0  credit_note,
  bank_details_changed
  ok   test_020 txt  INR   32273.00  approvals=1  duplicate,
  bank_details_changed

  documents 20 (txt 14, eml 4, json 2)  need review 15  ready 5  two or more
  rules 7  suppliers 18
  rule counts: credit_note 2, duplicate 3, gstin_invalid 2, vendor_unknown 3,
  vendor_new 1, bank_details_changed 4, tax_type_mismatch 2, totals_mismatch 1,
  foreign_currency 2, suspicious_content 2

  ALL CHECKS PASSED: every problem found is one that was put there on purpose.

> cross verify if everything is alright.

● I'll check it a second way instead of just re-running check.py. A new,
  separate script will read the values out of the documents without looking at
  the labels, work out the rules, and only then compare. I'll also re-read every
  document myself.

  Ran 3 shell commands (ctrl+o to expand)

● My re-read found nothing wrong in the documents. The crash is a bug in my new
  script: it read the invoice number 26-27/0212 in test_012 as a date. I'll fix
  that so the run covers all 20.

  Ran 1 shell command (ctrl+o to expand)

● Everything checks out: I found no errors in the documents, labels or notes,
  and I changed nothing this round.

  ┌────────────────────────────────────────────────────────────┬────────────┐
  │                       What I checked                       │   Result   │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ A second script, sharing no code with check.py, read the   │ All 20     │
  │ key fields from each document, worked out the section 3    │ agree      │
  │ rules and approvals, then compared them with the labels    │            │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ Quantity × rate = amount on every line                     │ All        │
  │                                                            │ correct    │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ I re-read the documents for realism, stray values and      │ Nothing to │
  │ anything that hints at the answer                          │  fix       │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ Reasons and formats in notes.md against the labels         │ All 20     │
  │                                                            │ match      │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ check.py run again                                         │ Passes     │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ Your five original files                                   │ Unchanged  │
  ├────────────────────────────────────────────────────────────┼────────────┤
  │ Your counts: 20 documents; 14 .txt, 4 .eml, 2 .json; 15    │            │
  │ need review, 5 don't; every code used; 7 documents break   │ All met    │
  │ two or more rules                                          │            │
  └────────────────────────────────────────────────────────────┴────────────┘

  The second script crashed on its first run because it mistook the invoice
  number OF/26-27/0212 for a date. That was a bug in my script, not in the
  document. A system that searches loosely for dates could make the same mistake
  on test_012.

  Not fully independent: for supplier names and the line items in .txt and .eml
  files, the second script used the label values. Those rest on check.py and my
  own reading.

  Your call:
  - test_014: the labels give the bank account as digits only (50200049568149)
    and the IFSC in small letters as printed (zeph0002956). If your scoring
    compares text exactly, a system that outputs ZEPH0002956 would be marked
    wrong. Either ignore case for IFSC when scoring, or tell me and I'll print
    it in capitals.
  - Cosmetic: in test_010 the item table is slightly wider than its border. I
    left it because it looks like normal scan output and affects no values.