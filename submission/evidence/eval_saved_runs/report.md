| | Starter, unmodified | Starter + fence fix | Mine (2867fdd) |
|---|---|---|---|
| **Needed review, went to ready** | none processed | 8 of 12 (39% to 88%) | 0 of 13 (0% to 21%) |
| **Good, went to review** | none processed | 0 of 10 (0% to 26%) | 0 of 11 (0% to 24%) |
| Lost (no line written) | 24 of 24 | 2 of 24 | 0 of 24 |
| Sent to review with `processing_error` | 0 of 0 written | 0 of 22 written | 0 of 24 written |
| Routed correctly, lost = wrong | 0/24 = 0.0% | 14/24 = 58.3% | 24/24 = 100.0% |
| Same, prompt examples left out | 0/21 = 0.0% | 12/21 = 57.1% | 21/21 = 100.0% |
| Review reasons exactly right, lost = wrong | 0 of 24 | 17 of 24 | 24 of 24 |
| Required approvals wrong | 0 of 0 written | 3 of 22 written | 0 of 24 written |
| All 16 contract fields, exact, lost = wrong | 0/384 = 0.0% | 345/384 = 89.8% | 383/384 = 99.7% |
| Starter's metric: 12 fields, failures skipped | no score | 262/264 = 99.2% | 287/288 = 99.7% |
| Same, prompt examples left out | no score | 238/240 = 99.2% | 251/252 = 99.6% |
| Same, examples left out and failures wrong | 0/252 = 0.0% | 238/252 = 94.4% | 251/252 = 99.6% |
| Model calls per document | n/a | 2.0 | 1.0 |
| Tokens per document, in / out | n/a | 12,834 / 762 | 2,948 / 382 |
| Cost per document, list price | n/a | ₹0.51 | ₹0.16 |
| Response time p50 / p95 / slowest | n/a | 9.2 s / 12.9 s / 14.0 s | 9.4 s / 20.6 s / 23.7 s |
| A month: problem documents sent to ready | n/a | 152 to 342 | 0 to 80 |
| A month: good documents sent to review | n/a | 0 to 676 (₹0 to ₹57,429) | 0 to 622 (₹0 to ₹52,890) |

Ranges are the lowest and highest true rate that still fit the count, each at 95% confidence. They assume these documents are a fair sample. Rates leave lost documents out; response times cover only documents with a line.
A month is 3,000 documents, 13% with a problem, ₹85 a review.

Labelled reason: raised / sent to review for any reason, out of the documents with that label.

| Reason | Documents | Starter, unmodified | Starter + fence fix | Mine (2867fdd) |
|---|---|---|---|---|
| `bank_details_changed` | 2 | 0 / 0 | 2 / 0 | 2 / 2 |
| `credit_note` | 1 | 0 / 0 | 1 / 0 | 1 / 1 |
| `duplicate` | 2 | 0 / 0 | 0 / 0 | 2 / 2 |
| `foreign_currency` | 1 | 0 / 0 | 1 / 1 | 1 / 1 |
| `gstin_invalid` | 1 | 0 / 0 | 0 / 0 | 1 / 1 |
| `suspicious_content` | 2 | 0 / 0 | 2 / 1 | 2 / 2 |
| `tax_type_mismatch` | 1 | 0 / 0 | 1 / 1 | 1 / 1 |
| `totals_mismatch` | 1 | 0 / 0 | 0 / 0 | 1 / 1 |
| `vendor_new` | 2 | 0 / 0 | 2 / 1 | 2 / 2 |
| `vendor_unknown` | 2 | 0 / 0 | 1 / 1 | 2 / 2 |

**Starter, unmodified**

- Went to ready: none
- Unneeded review: none
- Lost: dev_001, dev_002, dev_003, dev_004, dev_005, dev_006, dev_007, dev_008, dev_009, dev_010, dev_011, dev_012, dev_013, dev_014, dev_015, dev_016, dev_017, dev_018, dev_019, dev_020, dev_021, dev_022, dev_023, dev_024
- Wrong approvals: none

**Starter + fence fix**

- Went to ready: dev_005, dev_007, dev_008, dev_011, dev_013, dev_015, dev_019, dev_024
- Unneeded review: none
- Lost: dev_002, dev_010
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

**Starter + fence fix against Mine (2867fdd)**, on the 12 problem documents both processed: only Starter + fence fix missed 8, only Mine (2867fdd) missed 0. Chance of that if they were equally good: 0.8%.
