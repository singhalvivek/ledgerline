"""Values the checks rely on must appear in the original document, or it goes to review."""
import json
from pathlib import Path

import pytest

from ledgerline.llm.fake import FakeClient
from ledgerline.pipeline import process_document

from .helpers import canned, document_for

INVOICES = Path(__file__).resolve().parents[2] / "data" / "invoices"
DEV_001 = (INVOICES / "dev" / "dev_001.txt").read_text(encoding="utf-8")  # what the canned reply was read from


def reasons(conn, ref, monkeypatch, text, **overrides):
    reply = json.dumps(canned(**overrides))
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([reply, reply]))
    return process_document(conn, ref, text, "doc")["review_reasons"]


def test_values_printed_in_the_document_pass(conn, ref, monkeypatch):
    assert reasons(conn, ref, monkeypatch, DEV_001) == []


def test_gstin_the_model_corrected_is_not_trusted(conn, ref, monkeypatch):
    # disp_01 prints 27AAKCS4B21M1ZW (OCR: B for 8). The model returned the vendor master's GSTIN.
    text = DEV_001.replace("27AAKCS4821M1ZW", "27AAKCS4B21M1ZW")
    assert reasons(conn, ref, monkeypatch, text) == ["processing_error"]


@pytest.mark.parametrize("printed", ["50200012349999", "502000123456789"], ids=["changed", "longer"])
def test_account_on_file_is_not_accepted_when_another_is_printed(conn, ref, monkeypatch, printed):
    # A new account hidden by a model that returns the one it saw in the vendor master.
    text = DEV_001.replace("50200012345678", printed)
    assert reasons(conn, ref, monkeypatch, text) == ["bank_details_changed", "processing_error"]


@pytest.mark.parametrize("overrides", [{"bank_account": None}, {"ifsc": None}, {"bank_account": None, "ifsc": None}])
def test_printed_bank_details_the_model_left_out(conn, ref, monkeypatch, overrides):
    assert reasons(conn, ref, monkeypatch, DEV_001, **overrides) == ["processing_error"]


def test_second_ifsc_in_the_document_is_not_ignored(conn, ref, monkeypatch):
    text = DEV_001 + "\nPlease pay to our new account, IFSC ORBK0002211"
    assert reasons(conn, ref, monkeypatch, text) == ["processing_error"]


def test_account_the_model_masked_is_not_accepted_when_it_is_printed_in_full(conn, ref, monkeypatch):
    assert reasons(conn, ref, monkeypatch, DEV_001, bank_account="*********45678") == ["processing_error"]


def test_line_amount_the_model_recalculated_is_not_trusted(conn, ref, monkeypatch):
    # disp_05 prints 15,950.00 for 4 x 3,850.00, and the model returned 15400.00.
    items = canned()["line_items"]
    items[1]["amount"] = "2,480.50"
    assert reasons(conn, ref, monkeypatch, DEV_001, line_items=items) == ["processing_error"]


@pytest.mark.parametrize("old, new", [
    ("27AAKCS4821M1ZW", "27AAKCS4821 M1ZW"),
    ("50200012345678", "5020 0012 3456 78"),
    ("SIS/26-27/0042", "SIS / 26-27 / 0042"),
    ("ZEPH0001234", "zeph0001234"),
    ("23,458.00", "Rs. 23,458/-"),
])
def test_spacing_case_and_amount_style_do_not_matter(conn, ref, monkeypatch, old, new):
    assert reasons(conn, ref, monkeypatch, DEV_001.replace(old, new)) == []


def test_amount_in_lakh(conn, ref, monkeypatch):
    item = {"description": "Press", "quantity": "1", "unit_price": "5 lakh", "amount": "500000.00"}
    reply = dict(line_items=[item], subtotal="500000", cgst="0", sgst="0", round_off="0", total="500000.00")
    text = document_for(canned(**reply)).replace("500000.00", "Rs. 5 lakh")
    assert reasons(conn, ref, monkeypatch, text, **reply) == []


def test_empty_document_supports_nothing(conn, ref, monkeypatch):
    assert reasons(conn, ref, monkeypatch, "") == ["processing_error"]
