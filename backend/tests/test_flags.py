"""Two rulings on disputed documents that go beyond AP_POLICY.md v3.2, each behind its own flag, off by default.

LEDGERLINE_FLAG_LINE_ARITHMETIC (disp_05): quantity x rate that doesn't match a line's amount. The differences on
the invoice are added up, with GST; ₹85.00 or more sends it to review as `line_amount_mismatch`.

LEDGERLINE_FLAG_DATED_AFTER_EMAIL (disp_06): an emailed invoice dated after the email was sent goes to review as
`dated_after_email`.

Each explains itself to the reviewer in `review_details`. Neither changes the approvals policy §4.1 requires.
"""
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from ledgerline import db
from ledgerline.cli import to_contract
from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.pipeline import process_bytes, process_document

from .helpers import document_for

FIXTURES = Path(__file__).parent / "fixtures"
DISPUTED = Path(__file__).resolve().parents[2] / "data" / "invoices" / "disputed"
FLAGS = ("LEDGERLINE_FLAG_LINE_ARITHMETIC", "LEDGERLINE_FLAG_DATED_AFTER_EMAIL")


@pytest.fixture(autouse=True)
def flags_off(monkeypatch):
    """Every test starts with both flags off, whatever the shell or .env says."""
    for name in FLAGS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def line_flag(monkeypatch):
    monkeypatch.setenv("LEDGERLINE_FLAG_LINE_ARITHMETIC", "1")


@pytest.fixture
def date_flag(monkeypatch):
    monkeypatch.setenv("LEDGERLINE_FLAG_DATED_AFTER_EMAIL", "1")


def disputed(conn, ref, document_id: str, suffix: str) -> dict:
    """A disputed document, with the model's recorded reply to it (gemini-3.5-flash-lite, masked_accounts run)."""
    reply = (FIXTURES / f"gemini_{document_id}_reply.txt").read_text(encoding="utf-8")
    path = DISPUTED / f"{document_id}{suffix}"
    return process_bytes(conn, ref, path.read_bytes(), document_id, filename=path.name, client=FakeClient([reply]))


def run(conn, ref, reply: dict, headers: str = "") -> dict:
    """Process a document that contains every value in `reply`, after any email `headers`."""
    text = json.dumps(reply)
    return process_document(conn, ref, headers + document_for(text), "doc_test", client=FakeClient([text]))


def lines_invoice(lines: list[tuple[str, str, str]], gst: str = "0", **overrides) -> dict:
    """The canned Sitara invoice with these (quantity, rate, amount) lines, and CGST and SGST that each charge
    half of `gst` (a fraction, such as "0.18"), so its totals add up."""
    line_sum = sum(Decimal(amount) for _, _, amount in lines)
    half = (line_sum * Decimal(gst) / 2).quantize(Decimal("0.01"))
    data = json.loads(json.dumps(CANNED_EXTRACTION))
    data.update(subtotal=f"{line_sum:.2f}", cgst=f"{half:.2f}", sgst=f"{half:.2f}", igst="0.00", round_off="0.00",
                total=f"{line_sum + 2 * half:.2f}",
                line_items=[{"description": f"Item {i}", "quantity": q, "unit_price": r, "amount": a}
                            for i, (q, r, a) in enumerate(lines, 1)])
    data.update(overrides)
    return data


# --- disp_05: quantity x rate -------------------------------------------------------------------------------------

def test_disp_05_is_ready_with_the_flags_off(conn, ref):
    invoice = disputed(conn, ref, "disp_05", ".txt")
    assert invoice["review_reasons"] == []
    assert invoice["review_details"] == {}


def test_disp_05_goes_to_review_with_the_difference_explained(conn, ref, line_flag):
    # Line 1 prints 4 x 3,850.00 as 15,950.00: ₹550.00 too much, ₹649.00 with the invoice's 18% GST.
    invoice = disputed(conn, ref, "disp_05", ".txt")
    assert invoice["review_reasons"] == ["line_amount_mismatch"]
    assert invoice["needs_review"] is True
    assert invoice["status"] == "needs_review"
    assert invoice["required_approvals"] == 1  # §4.1: under ₹5,00,000, one approval, flag or not
    detail = invoice["review_details"]["line_amount_mismatch"]
    assert "4 × ₹3,850.00 = ₹15,400.00" in detail
    assert "₹15,950.00" in detail
    assert "₹550.00" in detail
    assert "₹649.00" in detail


def test_a_difference_of_exactly_85_rupees_goes_to_review(conn, ref, line_flag):
    invoice = run(conn, ref, lines_invoice([("10", "100.00", "1085.00")]))
    assert invoice["review_reasons"] == ["line_amount_mismatch"]


def test_a_difference_under_85_rupees_stays_ready(conn, ref, line_flag):
    invoice = run(conn, ref, lines_invoice([("10", "100.00", "1084.99")]))
    assert invoice["review_reasons"] == []
    assert invoice["review_details"] == {}


def test_gst_on_the_difference_counts(conn, ref, line_flag):
    # ₹80.00 off is under ₹85, but with 18% GST Meridian would pay ₹94.40 more.
    invoice = run(conn, ref, lines_invoice([("10", "100.00", "1080.00")], gst="0.18"))
    assert invoice["review_reasons"] == ["line_amount_mismatch"]
    assert "₹94.40" in invoice["review_details"]["line_amount_mismatch"]


def test_differences_are_added_up_over_the_whole_invoice(conn, ref, line_flag):
    # ₹30.00 on each of three lines: none reaches ₹85 alone, the invoice does.
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "530.00")] * 3))
    assert invoice["review_reasons"] == ["line_amount_mismatch"]
    assert "₹90.00" in invoice["review_details"]["line_amount_mismatch"]


def test_a_line_billed_too_little_does_not_cancel_one_billed_too_much(conn, ref, line_flag):
    # +₹100 and -₹100 net to nothing, but both lines are wrong: the sizes of the differences are added.
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "600.00"), ("1", "500.00", "400.00")]))
    assert invoice["review_reasons"] == ["line_amount_mismatch"]
    assert "₹200.00" in invoice["review_details"]["line_amount_mismatch"]


def test_lines_without_a_quantity_or_rate_are_not_compared(conn, ref, line_flag):
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "500.00")], line_items=[
        {"description": "Freight", "quantity": None, "unit_price": None, "amount": "900.00"},
        {"description": "Packing", "quantity": "2", "unit_price": None, "amount": "900.00"},
    ], subtotal="1800.00", total="1800.00"))
    assert invoice["review_reasons"] == []


def test_a_rounded_fractional_quantity_is_not_a_mismatch(conn, ref, line_flag):
    # 4.25 MT x ₹1,234.57 = ₹5,246.9225, printed ₹5,246.92.
    invoice = run(conn, ref, lines_invoice([("4.25", "1234.57", "5246.92")]))
    assert invoice["review_reasons"] == []


def test_two_approvals_stay_two_for_a_high_value_mismatch(conn, ref, line_flag):
    invoice = run(conn, ref, lines_invoice([("100", "5000.00", "505000.00")]))
    assert invoice["review_reasons"] == ["line_amount_mismatch"]
    assert invoice["required_approvals"] == 2  # §4.1: ₹5,00,000.00 or more


def test_the_line_flag_does_not_raise_the_date_reason(conn, ref, line_flag):
    invoice = disputed(conn, ref, "disp_06", ".eml")
    assert invoice["review_reasons"] == []


# --- disp_06: dated after the email was sent ----------------------------------------------------------------------

def email(sent: str) -> str:
    return f"From: Accounts <accounts@vendor.example>\nTo: ap@meridian-precision.example\nDate: {sent}\n\n"


def test_disp_06_is_ready_with_the_flags_off(conn, ref):
    invoice = disputed(conn, ref, "disp_06", ".eml")
    assert invoice["review_reasons"] == []
    assert invoice["review_details"] == {}


def test_disp_06_goes_to_review_showing_both_dates(conn, ref, date_flag):
    invoice = disputed(conn, ref, "disp_06", ".eml")
    assert invoice["review_reasons"] == ["dated_after_email"]
    assert invoice["needs_review"] is True
    assert invoice["required_approvals"] == 1
    detail = invoice["review_details"]["dated_after_email"]
    assert "25 Jun 2026" in detail
    assert "28 Apr 2026" in detail


def test_an_invoice_dated_the_day_the_email_was_sent_stays_ready(conn, ref, date_flag):
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "500.00")], invoice_date="28/04/2026"),
                  headers=email("Tue, 28 Apr 2026 12:05:00 +0530"))
    assert invoice["review_reasons"] == []


def test_an_invoice_dated_the_day_after_the_email_goes_to_review(conn, ref, date_flag):
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "500.00")], invoice_date="29/04/2026"),
                  headers=email("Tue, 28 Apr 2026 12:05:00 +0530"))
    assert invoice["review_reasons"] == ["dated_after_email"]


def test_the_send_date_is_the_senders_own(conn, ref, date_flag):
    # Sent at 23:30 on 28 April in UTC-7, which is already 29 April in India. The vendor dated it the 29th, a day
    # after it sent it.
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "500.00")], invoice_date="29/04/2026"),
                  headers=email("Tue, 28 Apr 2026 23:30:00 -0700"))
    assert invoice["review_reasons"] == ["dated_after_email"]


def test_only_emails_are_checked(conn, ref, date_flag):
    # A scanned invoice that prints a date line is not an email: there is no send date to compare with.
    invoice = run(conn, ref, lines_invoice([("1", "500.00", "500.00")], invoice_date="29/04/2026"),
                  headers="Date: Tue, 28 Apr 2026 12:05:00 +0530\n")
    assert invoice["review_reasons"] == []


def test_the_date_flag_does_not_raise_the_line_reason(conn, ref, date_flag):
    invoice = disputed(conn, ref, "disp_05", ".txt")
    assert invoice["review_reasons"] == []


# --- both -----------------------------------------------------------------------------------------------------------

def test_flag_values_other_than_on_leave_it_off(conn, ref, monkeypatch):
    monkeypatch.setenv("LEDGERLINE_FLAG_LINE_ARITHMETIC", "0")
    assert disputed(conn, ref, "disp_05", ".txt")["review_reasons"] == []


def test_a_database_from_before_the_flags_still_opens_and_saves(tmp_path, ref, line_flag):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript(db.SCHEMA.replace("    review_details_json TEXT,\n", ""))
    old.close()
    conn = db.connect(path)
    try:
        invoice = disputed(conn, ref, "disp_05", ".txt")
        assert "line_amount_mismatch" in invoice["review_details"]
    finally:
        conn.close()


def test_the_predictions_line_carries_the_explanation(conn, ref, line_flag):
    line = json.loads(json.dumps(to_contract(disputed(conn, ref, "disp_05", ".txt")), ensure_ascii=False))
    assert line["review_reasons"] == ["line_amount_mismatch"]
    assert "₹649.00" in line["review_details"]["line_amount_mismatch"]


def test_the_predictions_line_has_empty_details_when_nothing_is_explained(conn, ref):
    assert to_contract(disputed(conn, ref, "disp_05", ".txt"))["review_details"] == {}
