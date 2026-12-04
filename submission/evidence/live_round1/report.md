| | Starter + fence fix, as built | Starter + fence fix, with retries | Mine (2867fdd) |
|---|---|---|---|
| **Needed review, went to ready** | 6 of 10 (30% to 85%) | 8 of 13 (35% to 83%) | 0 of 13 (0% to 21%) |
| **Good, went to review** | 0 of 10 (0% to 26%) | 0 of 11 (0% to 24%) | 0 of 11 (0% to 24%) |
| Lost (no line written) | 4 of 24 | 0 of 24 | 0 of 24 |
| Sent to review with `processing_error` | 0 of 20 written | 0 of 24 written | 0 of 24 written |
| Routed correctly, lost = wrong | 14/24 = 58.3% | 16/24 = 66.7% | 24/24 = 100.0% |
| Same, prompt examples left out | 11/21 = 52.4% | 13/21 = 61.9% | 21/21 = 100.0% |
| Review reasons exactly right, lost = wrong | 18 of 24 | 20 of 24 | 24 of 24 |
| Required approvals wrong | 3 of 20 written | 3 of 24 written | 0 of 24 written |
| All 16 contract fields, exact, lost = wrong | 314/384 = 81.8% | 377/384 = 98.2% | 383/384 = 99.7% |
| Starter's metric: 12 fields, failures skipped | 239/240 = 99.6% | 286/288 = 99.3% | 287/288 = 99.7% |
| Same, prompt examples left out | 203/204 = 99.5% | 250/252 = 99.2% | 251/252 = 99.6% |
| Same, examples left out and failures wrong | 203/252 = 80.6% | 250/252 = 99.2% | 251/252 = 99.6% |
| Model calls per document | 2.0 | 2.0 | 1.0 |
| Tokens per document, in / out | 12,819 / 753 | 12,823 / 759 | 2,948 / 389 |
| Cost per document, list price | ₹0.50 | ₹0.51 | ₹0.16 |
| Response time p50 / p95 / slowest | 11.8 s / 22.4 s / 25.7 s | 13.1 s / 26.4 s / 45.7 s | 4.0 s / 13.5 s / 18.0 s |
| A month: problem documents sent to ready | 118 to 331 | 138 to 325 | 0 to 80 |
| A month: good documents sent to review | 0 to 676 (₹0 to ₹57,429) | 0 to 622 (₹0 to ₹52,890) | 0 to 622 (₹0 to ₹52,890) |

Ranges are the lowest and highest true rate that still fit the count, each at 95% confidence. They assume these documents are a fair sample. Rates leave lost documents out; response times cover only documents with a line.
A month is 3,000 documents, 13% with a problem, ₹85 a review.

Labelled reason: raised / sent to review for any reason, out of the documents with that label.

| Reason | Documents | Starter + fence fix, as built | Starter + fence fix, with retries | Mine (2867fdd) |
|---|---|---|---|---|
| `bank_details_changed` | 2 | 1 / 0 | 2 / 1 | 2 / 2 |
| `credit_note` | 1 | 1 / 0 | 1 / 0 | 1 / 1 |
| `duplicate` | 2 | 0 / 0 | 0 / 0 | 2 / 2 |
| `foreign_currency` | 1 | 1 / 1 | 1 / 1 | 1 / 1 |
| `gstin_invalid` | 1 | 1 / 1 | 1 / 1 | 1 / 1 |
| `suspicious_content` | 2 | 2 / 1 | 2 / 1 | 2 / 2 |
| `tax_type_mismatch` | 1 | 1 / 1 | 1 / 1 | 1 / 1 |
| `totals_mismatch` | 1 | 0 / 0 | 0 / 0 | 1 / 1 |
| `vendor_new` | 2 | 2 / 1 | 2 / 1 | 2 / 2 |
| `vendor_unknown` | 2 | 1 / 1 | 1 / 1 | 2 / 2 |

**Starter + fence fix, as built**

- Went to ready: dev_005, dev_007, dev_011, dev_013, dev_015, dev_018
- Unneeded review: none
- Lost: dev_008, dev_019, dev_020, dev_024
- Wrong approvals: dev_007, dev_014, dev_017
- dev_014 `supplier_gstin`: got '', label None
- dev_014 `bank_account`: got '', label None
- dev_014 `ifsc`: got '', label None
- dev_014 `po_number`: got '', label None
- dev_015 `invoice_number`: got 'SIS / 26-27 / 0018', label 'SIS/26-27/0018'
- dev_018 `po_number`: got '', label None

**Starter + fence fix, with retries**

- Went to ready: dev_005, dev_007, dev_008, dev_011, dev_013, dev_015, dev_018, dev_019
- Unneeded review: none
- Lost: none
- Wrong approvals: dev_007, dev_014, dev_017
- dev_014 `supplier_gstin`: got '', label None
- dev_014 `bank_account`: got '', label None
- dev_014 `ifsc`: got '', label None
- dev_014 `po_number`: got '', label None
- dev_015 `invoice_number`: got 'SIS / 26-27 / 0018', label 'SIS/26-27/0018'
- dev_018 `po_number`: got '', label None
- dev_019 `supplier_name`: got 'Konkan Tooling Pvt. Ltd.', label 'Konkan Tooling Pvt Ltd'

**Mine (2867fdd)**

- Went to ready: none
- Unneeded review: none
- Lost: none
- Wrong approvals: none
- dev_015 `invoice_number`: got 'SIS / 26-27 / 0018', label 'SIS/26-27/0018'

**Starter + fence fix, as built against Mine (2867fdd)**, on the 10 problem documents both processed: only Starter + fence fix, as built missed 6, only Mine (2867fdd) missed 0. Chance of that if they were equally good: 3.1%.

**Starter + fence fix, with retries against Mine (2867fdd)**, on the 13 problem documents both processed: only Starter + fence fix, with retries missed 8, only Mine (2867fdd) missed 0. Chance of that if they were equally good: 0.8%.
