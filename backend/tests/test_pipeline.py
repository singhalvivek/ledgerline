import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ledgerline import db, pipeline
from ledgerline.cli import to_contract
from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.pipeline import normalize, process_document

from .helpers import document_for


def test_process_document_persists_invoice(conn, ref, fake_llm):
    invoice = process_document(conn, ref, document_for(), "doc_001", filename="doc_001.txt")
    assert invoice["supplier_name"] == "Sitara Industrial Supplies Pvt. Ltd."
    assert invoice["total"] == 23458.0
    assert invoice["invoice_date"] == "2026-04-25"
    assert invoice["status"] == "ready_for_approval"
    assert invoice["usage"]["llm_calls"] == 1


def test_document_text_reaches_the_model(conn, ref, fake_llm):
    process_document(conn, ref, "UNIQUE-MARKER-123", "doc_002")
    assert "UNIQUE-MARKER-123" in fake_llm.calls[0][1]


def test_line_items_are_stored(conn, ref, fake_llm):
    invoice = process_document(conn, ref, document_for(), "doc_003")
    assert [item["amount"] for item in invoice["line_items"]] == [17400.0, 2480.0]


def _invoice_date(conn, ref, monkeypatch, **overrides):
    reply = json.dumps({**CANNED_EXTRACTION, "invoice_date": "04/03/2026", **overrides})
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([reply, reply]))
    return process_document(conn, ref, document_for(reply), "doc")["invoice_date"]


def test_printed_date_is_day_first_for_indian_vendors_and_month_first_for_us_ones(conn, ref, monkeypatch):
    assert _invoice_date(conn, ref, monkeypatch) == "2026-03-04"
    # dev_014: CloudNimbus is a US vendor in the vendor master, so 04/03/2026 is 3 April.
    assert _invoice_date(conn, ref, monkeypatch, currency="USD", supplier_gstin=None,
                         supplier_name="CloudNimbus Inc.") == "2026-04-03"


def test_amounts_stay_exact_decimals_from_reply_to_database(conn, ref, fake_llm):
    invoice = process_document(conn, ref, document_for(), "doc")
    assert str(invoice["cgst"]) == "1789.20"
    assert str(invoice["total"]) == "23458.00"
    assert str(invoice["line_items"][0]["amount"]) == "17400.00"
    stored = conn.execute("SELECT typeof(total), total, typeof(cgst), cgst FROM invoices").fetchone()
    assert tuple(stored) == ("text", "23458.00", "text", "1789.20")


def test_line_items_in_the_contract_are_strings(conn, ref, fake_llm):
    line = to_contract(process_document(conn, ref, document_for(), "doc"))["line_items"][0]
    assert line == {"description": "SS Hex Bolt M10x40 (Box/100)", "quantity": "12", "unit_price": "1450.00",
                    "amount": "17400.00"}


def test_total_printed_in_lakh_reaches_the_approval_threshold(conn, ref, monkeypatch):
    item = {"description": "Press", "quantity": "1", "unit_price": "5 lakh", "amount": "Rs. 5,00,000/-"}
    reply = json.dumps({**CANNED_EXTRACTION, "line_items": [item], "subtotal": "5 lakh", "cgst": "0.00",
                        "sgst": "0.00", "round_off": "0.00", "total": "Rs. 5 lakh"})
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([reply, reply]))
    invoice = process_document(conn, ref, document_for(reply), "doc")
    assert (invoice["review_reasons"], invoice["required_approvals"]) == ([], 2)


DEV = Path(__file__).resolve().parents[2] / "data" / "invoices" / "dev"


@pytest.mark.parametrize("returned, text, expected", [
    # The letterhead is in capitals; the signature line says "for Sitara Industrial Supplies Pvt. Ltd."
    ("SITARA INDUSTRIAL SUPPLIES PVT. LTD.", (DEV / "dev_001.txt").read_text(encoding="utf-8"),
     "Sitara Industrial Supplies Pvt. Ltd."),
    ("BHARAT ABRASIVES & CHEMICALS PVT. LTD.", (DEV / "dev_008.txt").read_text(encoding="utf-8"),
     "Bharat Abrasives & Chemicals Pvt. Ltd."),
    ("OM BEARINGS LLP", "OM BEARINGS LLP\nfor Om  Bearings\nLLP", "Om Bearings LLP"),  # broken over two lines
    ("OM BEARINGS LLP", "OM BEARINGS LLP\nGSTIN 1", "OM BEARINGS LLP"),  # only capitals are printed: keep them
    ("OM BEARINGS LLP", "OM BEARINGS LLP\nsales@om bearings llp", "OM BEARINGS LLP"),  # not a normal spelling
    ("OM BEARINGS LLP", "OM BEARINGS LLP\nfor Om Bearings Pvt. Ltd.", "OM BEARINGS LLP"),  # another company
    ("ROM TOOLS", "ROM TOOLS\nfor Chrom Tools", "ROM TOOLS"),  # part of a longer word
    ("Om Bearings LLP", "OM BEARINGS LLP\nfor Om Bearings LLP", "Om Bearings LLP"),
    (None, "OM BEARINGS LLP", None),
])
def test_supplier_name_in_capitals_uses_the_normal_spelling_if_printed(returned, text, expected):
    assert normalize({"supplier_name": returned}, raw_text=text).supplier_name == expected


def test_two_copies_processed_at_the_same_moment_are_not_both_ready(tmp_path, ref, monkeypatch):
    text = (DEV / "dev_001.txt").read_text(encoding="utf-8")
    both_replied = threading.Barrier(2, timeout=10)
    real_checks = pipeline.run_checks

    class Client(FakeClient):
        def complete(self, *args, **kwargs):
            both_replied.wait()
            return super().complete(*args, **kwargs)

    def slow_checks(*args, **kwargs):
        reasons = real_checks(*args, **kwargs)
        time.sleep(0.3)  # time for the other copy to be checked before this one is saved
        return reasons

    def process(document_id):
        connection = db.connect(str(tmp_path / "shared.db"))  # each process has its own
        try:
            return process_document(connection, ref, text, document_id, client=Client())["review_reasons"]
        finally:
            connection.close()

    db.connect(str(tmp_path / "shared.db")).close()
    monkeypatch.setattr(pipeline, "run_checks", slow_checks)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(process, ["a", "b"]))
    assert sorted(results) == [[], ["duplicate"]]


def test_a_failed_check_does_not_leave_the_database_locked(tmp_path, conn, ref, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("bug in a check")

    monkeypatch.setattr(pipeline, "run_checks", broken)
    invoice = process_document(conn, ref, document_for(), "a", client=FakeClient())
    assert invoice["review_reasons"] == ["processing_error"]
    assert not conn.in_transaction
