"""Rules that go beyond AP_POLICY.md v3.2, from the rulings on the disputed documents (submission/RULINGS.md).

Each is behind its own flag, off by default and on when the environment variable LEDGERLINE_FLAG_<NAME> is 1, true,
yes or on. Each adds its own review-reason code, which the policy allows only behind a flag (README Part 2), and
explains it to the reviewer in plain language. None changes how many approvals a document needs (policy §4.1).
"""
from __future__ import annotations

import os
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from email.parser import HeaderParser
from email.utils import parsedate_to_datetime

from .models import Invoice

PAISE = Decimal("0.01")
REVIEW_COST = Decimal("85.00")  # the CFO's cost of one review: a smaller difference isn't worth one


def enabled(name: str) -> bool:
    """Read at each call, so a flag can be switched without a restart and tests can set it."""
    return os.getenv(f"LEDGERLINE_FLAG_{name}", "").strip().lower() in ("1", "true", "yes", "on")


def _rupees(amount: Decimal) -> str:
    """₹ with Indian digit grouping: 1234567.5 -> ₹12,34,567.50."""
    whole, paise = f"{abs(amount):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    grouped = ",".join([*re.findall(r"\d{1,2}(?=(?:\d{2})*$)", head), tail]) if head else tail
    return f"{'-' if amount < 0 else ''}₹{grouped}.{paise}"


def _number(value: Decimal) -> str:
    """A quantity as printed: 4 not 4.00, 4.25 as 4.25."""
    return format(value.normalize(), "f")


def check_line_arithmetic(inv: Invoice) -> dict[str, str]:
    """disp_05. Compare each line's amount with quantity x rate, and add up the differences over the invoice, with
    GST at the invoice's own rate. ₹85.00 or more goes to review.

    The sizes of the differences are added, so a line billed too little doesn't hide one billed too much. A line
    without both a quantity and a rate can't be checked and is left out. Only INR invoices: the threshold is in
    rupees, and a foreign-currency invoice goes to review anyway.
    """
    if (inv.currency or "").strip().upper() != "INR":
        return {}
    wrong: list[str] = []
    difference = Decimal("0.00")
    for number, item in enumerate(inv.line_items, 1):
        if item.quantity is None or item.unit_price is None:
            continue
        expected = (item.quantity * item.unit_price).quantize(PAISE, ROUND_HALF_UP)
        off = item.amount - expected
        if off:
            difference += abs(off)
            wrong.append(f"Line {number}: {_number(item.quantity)} × {_rupees(item.unit_price)} = "
                         f"{_rupees(expected)}, billed {_rupees(item.amount)} "
                         f"({_rupees(abs(off))} {'more' if off > 0 else 'less'}).")
    if not wrong:
        return {}
    line_sum = sum((item.amount for item in inv.line_items), Decimal("0.00"))
    tax = inv.cgst + inv.sgst + inv.igst
    gst_rate = tax / line_sum if line_sum else Decimal(0)
    with_gst = (difference * (1 + gst_rate)).quantize(PAISE, ROUND_HALF_UP)
    if with_gst < REVIEW_COST:
        return {}
    return {"line_amount_mismatch": (
        f"Quantity × rate doesn't match the amount on {len(wrong)} line{'s' if len(wrong) > 1 else ''}. "
        + " ".join(wrong)
        + f" Difference {_rupees(difference)}, {_rupees(with_gst)} with GST at the invoice's rate.")}


def _sent_on(raw_text: str) -> date | None:
    """The date an email was sent, from its Date header, in the sender's own time zone. None if not an email.

    An email starts with headers; a scanned or e-invoice doesn't. Both From and Date are required, so a document
    that happens to start with a printed "Date:" line isn't taken for one.
    """
    headers = HeaderParser().parsestr(raw_text, headersonly=True)
    if not headers["From"] or not headers["Date"]:
        return None
    try:
        return parsedate_to_datetime(headers["Date"]).date()
    except (TypeError, ValueError):
        return None


def check_dated_after_email(inv: Invoice, raw_text: str | None) -> dict[str, str]:
    """disp_06. An emailed invoice dated after the email was sent: the date is the vendor's choice, and it decides
    vendor_new and the financial year. Policy §1 still makes the printed date the document date."""
    sent = _sent_on(raw_text) if raw_text else None
    if sent is None or inv.invoice_date is None or inv.invoice_date <= sent:
        return {}
    days = (inv.invoice_date - sent).days
    return {"dated_after_email": (
        f"The invoice is dated {inv.invoice_date:%d %b %Y}, but the email it came in was sent on {sent:%d %b %Y}, "
        f"{days} day{'s' if days > 1 else ''} earlier.")}


def flagged_checks(inv: Invoice, raw_text: str | None) -> dict[str, str]:
    """The review reasons the flagged rules add, each with its explanation for the reviewer."""
    details: dict[str, str] = {}
    if enabled("LINE_ARITHMETIC"):
        details.update(check_line_arithmetic(inv))
    if enabled("DATED_AFTER_EMAIL"):
        details.update(check_dated_after_email(inv, raw_text))
    return details
