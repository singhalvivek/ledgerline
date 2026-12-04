import json

from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.pipeline import process_document


def test_process_document_persists_invoice(conn, ref, fake_llm):
    invoice = process_document(conn, ref, "INVOICE TEXT", "doc_001", filename="doc_001.txt")
    assert invoice["supplier_name"] == "Sitara Industrial Supplies Pvt. Ltd."
    assert invoice["total"] == 23458.0
    assert invoice["invoice_date"] == "2026-04-25"
    assert invoice["status"] == "ready_for_approval"
    assert invoice["usage"]["llm_calls"] == 2


def test_document_text_reaches_the_model(conn, ref, fake_llm):
    process_document(conn, ref, "UNIQUE-MARKER-123", "doc_002")
    assert "UNIQUE-MARKER-123" in fake_llm.calls[0][1]


def test_line_items_are_stored(conn, ref, fake_llm):
    invoice = process_document(conn, ref, "INVOICE TEXT", "doc_003")
    assert [item["amount"] for item in invoice["line_items"]] == [17400.0, 2480.0]


def _invoice_date(conn, ref, monkeypatch, **overrides):
    reply = json.dumps({**CANNED_EXTRACTION, "invoice_date": "04/03/2026", **overrides})
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([reply, reply]))
    return process_document(conn, ref, "text", "doc")["invoice_date"]


def test_printed_date_is_day_first_for_indian_vendors_and_month_first_for_us_ones(conn, ref, monkeypatch):
    assert _invoice_date(conn, ref, monkeypatch) == "2026-03-04"
    # dev_014: CloudNimbus is a US vendor in the vendor master, so 04/03/2026 is 3 April.
    assert _invoice_date(conn, ref, monkeypatch, currency="USD", supplier_gstin=None,
                         supplier_name="CloudNimbus Inc.") == "2026-04-03"
