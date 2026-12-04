| | First run, unseen (2867fdd) | After fixes, no longer unseen |
|---|---|---|
| **Needed review, went to ready** | 0 of 15 (0% to 18%) | 0 of 15 (0% to 18%) |
| **Good, went to review** | 0 of 5 (0% to 45%) | 0 of 5 (0% to 45%) |
| Lost (no line written) | 0 of 20 | 0 of 20 |
| Sent to review with `processing_error` | 1 of 20 written | 0 of 20 written |
| Routed correctly, lost = wrong | 20/20 = 100.0% | 20/20 = 100.0% |
| Same, prompt examples left out | 20/20 = 100.0% | 20/20 = 100.0% |
| Review reasons exactly right, lost = wrong | 19 of 20 | 20 of 20 |
| Required approvals wrong | 0 of 20 written | 0 of 20 written |
| All 16 contract fields, exact, lost = wrong | 307/320 = 95.9% | 320/320 = 100.0% |
| Starter's metric: 12 fields, failures skipped | 232/240 = 96.7% | 240/240 = 100.0% |
| Same, prompt examples left out | 232/240 = 96.7% | 240/240 = 100.0% |
| Same, examples left out and failures wrong | 232/240 = 96.7% | 240/240 = 100.0% |
| Model calls per document | 1.0 | 1.0 |
| Tokens per document, in / out | 3,009 / 466 | 3,009 / 466 |
| Cost per document, list price | ₹0.18 | ₹0.18 |
| Response time p50 / p95 / slowest | 4.3 s / 29.0 s / 40.8 s | 4.3 s / 29.0 s / 40.8 s |
| A month: problem documents sent to ready | 0 to 71 | 0 to 71 |
| A month: good documents sent to review | 0 to 1,176 (₹0 to ₹99,992) | 0 to 1,176 (₹0 to ₹99,992) |

Ranges are the lowest and highest true rate that still fit the count, each at 95% confidence. They assume these documents are a fair sample. Rates leave lost documents out; response times cover only documents with a line.
A month is 3,000 documents, 13% with a problem, ₹85 a review.

Labelled reason: raised / sent to review for any reason, out of the documents with that label.

| Reason | Documents | First run, unseen (2867fdd) | After fixes, no longer unseen |
|---|---|---|---|
| `bank_details_changed` | 4 | 4 / 4 | 4 / 4 |
| `credit_note` | 2 | 2 / 2 | 2 / 2 |
| `duplicate` | 3 | 3 / 3 | 3 / 3 |
| `foreign_currency` | 2 | 2 / 2 | 2 / 2 |
| `gstin_invalid` | 2 | 2 / 2 | 2 / 2 |
| `suspicious_content` | 2 | 2 / 2 | 2 / 2 |
| `tax_type_mismatch` | 2 | 2 / 2 | 2 / 2 |
| `totals_mismatch` | 1 | 0 / 1 | 1 / 1 |
| `vendor_new` | 1 | 1 / 1 | 1 / 1 |
| `vendor_unknown` | 3 | 3 / 3 | 3 / 3 |

**First run, unseen (2867fdd)**

- Went to ready: none
- Unneeded review: none
- Lost: none
- Wrong approvals: none
- test_010 `supplier_name`: got None, label 'Unique Steel Works & Co.'
- test_010 `supplier_gstin`: got None, label '06BEDFU5690T1ZZ'
- test_010 `invoice_number`: got None, label 'UNI/1042'
- test_010 `invoice_date`: got None, label '2026-04-28'
- test_010 `bank_account`: got None, label '50200080409915'
- test_010 `ifsc`: got None, label 'ZEPH0001838'
- test_010 `po_number`: got None, label 'PO-2026-0119'
- test_010 `subtotal`: got None, label '604140.00'
- test_010 `igst`: got '0.00', label '108745.20'
- test_010 `round_off`: got '0.00', label '-0.20'
- test_010 `total`: got None, label '712885.00'
- test_010 `line_items`: got [], label [{'description': 'MS Plate 12 mm IS 2062', 'quantity': '4.250', 'unit_price': '58400.00', 'amount': '248200.00'}, {'description': 'MS Angle 50x50x6', 'quantity': '2.800', 'unit_price': '56250.00', 'amount': '157500.00'}, {'description': 'MS Channel ISMC 100', 'quantity': '3.150', 'unit_price': '57600.00', 'amount': '181440.00'}, {'description': 'Gas Cutting Charges', 'quantity': '64', 'unit_price': '125.00', 'amount': '8000.00'}, {'description': 'Loading and Handling', 'quantity': '1', 'unit_price': '4500.00', 'amount': '4500.00'}]
- test_014 `bank_account`: got '5020 0049 5681 49', label '50200049568149'

**After fixes, no longer unseen**

- Went to ready: none
- Unneeded review: none
- Lost: none
- Wrong approvals: none

**First run, unseen (2867fdd) against After fixes, no longer unseen**, on the 15 problem documents both processed: only First run, unseen (2867fdd) missed 0, only After fixes, no longer unseen missed 0. Chance of that if they were equally good: 100.0%.
