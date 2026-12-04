"""Deterministic checks.

Their results decide routing: every reason they return sends the document to review (see routing.py).
They are also stored as `warnings`, so reviewers can tell the code's findings from the model's.
"""
from __future__ import annotations

import logging
import re
import sqlite3
from datetime import date
from decimal import Decimal

from .flags import flagged_checks
from .grounding import fields_not_in_document
from .masking import accounts_shown
from .models import Invoice
from .reference import ReferenceData
from .suspicious import check_suspicious_content

logger = logging.getLogger(__name__)

GSTIN_PATTERN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]")
GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
BUYER_STATE_CODE = "27"  # Maharashtra, Meridian's own; run_checks passes the one in buyer.json


def gstin_checksum(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        product = GSTIN_ALPHABET.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return GSTIN_ALPHABET[(36 - total % 36) % 36]


def is_valid_gstin(gstin: str | None) -> bool:
    """Validate a GSTIN's format and check character (policy Appendix A)."""
    value = normalize_gstin(gstin)
    return GSTIN_PATTERN.fullmatch(value) is not None and gstin_checksum(value[:14]) == value[14]


def is_domestic(currency: str | None) -> bool:
    return (currency or "").strip().upper() == "INR"


def normalize_gstin(gstin: str | None) -> str:
    return "".join((gstin or "").split()).upper()


def supplier_key(currency: str | None, gstin: str | None, name: str | None) -> tuple[str, str] | None:
    """Policy §1: the GSTIN for domestic documents, the name without case, spaces or punctuation for foreign."""
    if is_domestic(currency):
        kind, value = "gstin", normalize_gstin(gstin)
    else:
        kind, value = "name", "".join(ch for ch in (name or "").casefold() if ch.isalnum())
    return (kind, value) if value else None


def find_vendor(ref: ReferenceData, inv: Invoice) -> dict | None:
    key = supplier_key(inv.currency, inv.supplier_gstin, inv.supplier_name)
    if key is None:
        return None
    for vendor in ref.vendors:
        if supplier_key(inv.currency, vendor["gstin"], vendor["legal_name"]) == key:
            return vendor
    return None


def check_required_fields(inv: Invoice) -> list[str]:
    """Without these, the duplicate, vendor_new, totals and credit note checks would pass silently."""
    complete = (inv.document_type in ("invoice", "credit_note") and inv.invoice_number and inv.invoice_date
                and inv.total is not None)
    return [] if complete else ["processing_error"]


def check_in_document(inv: Invoice, raw_text: str) -> list[str]:
    """A value the document doesn't contain was not read from it, so no check on it can be trusted."""
    missing = fields_not_in_document(inv, raw_text)
    if missing:
        logger.warning("[not in document] %s: %s", inv.invoice_number, ", ".join(missing))
    return ["processing_error"] if missing else []


def check_vendor(vendor: dict | None) -> list[str]:
    return [] if vendor else ["vendor_unknown"]


def check_credit_note(inv: Invoice) -> list[str]:
    return ["credit_note"] if inv.document_type == "credit_note" else []


def check_foreign_currency(inv: Invoice) -> list[str]:
    return [] if is_domestic(inv.currency) else ["foreign_currency"]


def check_vendor_new(inv: Invoice, vendor: dict | None) -> list[str]:
    """Policy §3: the vendor was onboarded fewer than 90 days before the document date."""
    if not vendor or not inv.invoice_date:
        return []
    try:
        onboarded_on = date.fromisoformat(vendor.get("onboarded_on", "").strip())
    except ValueError:  # bad reference data: don't guess, send it to a person
        return ["processing_error"]
    return ["vendor_new"] if (inv.invoice_date - onboarded_on).days < 90 else []


def check_gstin(inv: Invoice) -> list[str]:
    if is_domestic(inv.currency) and not is_valid_gstin(inv.supplier_gstin):
        return ["gstin_invalid"]
    return []


def check_tax_type(inv: Invoice, buyer_state: str = BUYER_STATE_CODE) -> list[str]:
    if not inv.supplier_gstin or not is_domestic(inv.currency):
        return []
    intra_state = normalize_gstin(inv.supplier_gstin)[:2] == buyer_state
    if intra_state and inv.igst > 0:
        return ["tax_type_mismatch"]
    if not intra_state and (inv.cgst > 0 or inv.sgst > 0):
        return ["tax_type_mismatch"]
    return []


def check_totals(inv: Invoice) -> list[str]:
    if inv.total is None:
        return []
    computed = sum((item.amount for item in inv.line_items), Decimal(0)) + inv.cgst + inv.sgst + inv.igst + inv.round_off
    # Policy §3: more than ₹1.00 off is a mismatch; exactly ₹1.00 is within tolerance.
    return [] if abs(computed - inv.total) <= Decimal("1.00") else ["totals_mismatch"]


def normalize_invoice_number(number: str | None) -> str:
    """Policy §1: uppercase, without spaces and / - # . (leading zeros are significant)."""
    return re.sub(r"[\s/\-#.]", "", str(number or "")).upper()


def financial_year(day: date) -> int:
    """The year the Indian financial year starts in: 1 April to 31 March."""
    return day.year if day.month >= 4 else day.year - 1


def check_duplicate(
    conn: sqlite3.Connection, ref: ReferenceData, inv: Invoice, org_id: str = "meridian"
) -> list[str]:
    """Policy §3: same supplier key, normalized number and FY, already paid or already processed by this org."""
    key = supplier_key(inv.currency, inv.supplier_gstin, inv.supplier_name)
    number = normalize_invoice_number(inv.invoice_number)
    if inv.document_type == "credit_note" or key is None or not number or not inv.invoice_date:
        return []  # a missing key, number or date already sends the document to review

    # Payment history has no currency column, so read its supplier the way this document's is read.
    earlier = [(supplier_key(inv.currency, p["supplier_gstin"], p["supplier_name"]), p["invoice_number"],
                p["invoice_date"]) for p in ref.paid_invoices]
    earlier += [(supplier_key(r["currency"], r["supplier_gstin"], r["supplier_name"]), r["invoice_number"],
                 r["invoice_date"]) for r in conn.execute(
                     "SELECT currency, supplier_gstin, supplier_name, invoice_number, invoice_date FROM invoices "
                     "WHERE org_id = ? AND document_type <> 'credit_note' AND invoice_date IS NOT NULL", (org_id,))]
    for other_key, other_number, other_date in earlier:
        if other_key != key or normalize_invoice_number(other_number) != number:
            continue
        try:
            same_year = financial_year(date.fromisoformat(other_date.strip())) == financial_year(inv.invoice_date)
        except ValueError:  # bad reference data: don't guess, send it to a person
            return ["processing_error"]
        if same_year:
            return ["duplicate"]
    return []


def _same_account(shown: str, on_file: str) -> bool:
    digits, file_digits = re.sub(r"[^0-9]", "", shown), re.sub(r"[^0-9]", "", on_file)
    if re.search(r"[*xX•]", shown):  # masked: compare the visible last digits, if there are at least four
        tail = re.search(r"[0-9]{4,}$", shown.strip())
        return tail is not None and file_digits.endswith(tail.group())
    return digits == file_digits


def check_bank_details(inv: Invoice, vendor: dict | None, raw_text: str | None = None) -> list[str]:
    """Policy §3. Details shown when the vendor has none on file count as different: nobody has verified them.

    Every account the document labels is compared, not only the one the model chose to return.
    """
    if not vendor:
        return []
    account, ifsc = str(inv.bank_account or ""), "".join(str(inv.ifsc or "").split()).upper()
    shown = [account, *accounts_shown(raw_text or "")]
    account_changed = any(any(ch.isdigit() for ch in number) and not _same_account(number, vendor["bank_account"] or "")
                          for number in shown)
    ifsc_changed = bool(ifsc) and ifsc != (vendor["ifsc"] or "").strip().upper()
    return ["bank_details_changed"] if account_changed or ifsc_changed else []


def run_checks(
    conn: sqlite3.Connection,
    ref: ReferenceData,
    inv: Invoice,
    org_id: str = "meridian",
    raw_text: str | None = None,
) -> list[str]:
    """Every policy rule that applies. `raw_text` is the original document; None skips the checks that read it."""
    vendor = find_vendor(ref, inv)
    reasons = (
        check_required_fields(inv)
        + check_credit_note(inv)
        + check_foreign_currency(inv)
        + check_gstin(inv)
        + check_vendor(vendor)
        + check_vendor_new(inv, vendor)
        + check_tax_type(inv, str(ref.buyer["state_code"]))
        + check_totals(inv)
        + check_duplicate(conn, ref, inv, org_id)
        + check_bank_details(inv, vendor, raw_text)
        + (check_suspicious_content(raw_text) + check_in_document(inv, raw_text) if raw_text is not None else [])
        + list(flagged_checks(inv, raw_text))  # off unless their LEDGERLINE_FLAG_ is set (flags.py)
    )
    return list(dict.fromkeys(reasons))
