"""Quantities printed with a unit. The documents are made up for these tests."""
import json

from ledgerline.cli import to_contract
from ledgerline.llm.fake import FakeClient
from ledgerline.pipeline import process_document

from .helpers import canned, document_for

STEEL = {
    "subtotal": "1,35,000.00", "cgst": "12,150.00", "sgst": "12,150.00", "round_off": "0.00", "total": "1,59,300.00",
    "line_items": [{"description": "Bright Bar EN1A", "quantity": "1.750 MT", "unit_price": "60,000.00",
                    "amount": "1,05,000.00"},
                   {"description": "Cutting", "quantity": "60 Nos.", "unit_price": "500.00", "amount": "30,000.00"}],
}


def process(conn, ref, **overrides):
    reply = canned(**overrides)
    return process_document(conn, ref, document_for(reply), "doc", client=FakeClient([json.dumps(reply)]))


def test_a_good_invoice_with_units_in_its_quantities_is_ready(conn, ref):
    invoice = process(conn, ref, **STEEL)
    assert invoice["review_reasons"] == []
    assert [item["quantity"] for item in to_contract(invoice)["line_items"]] == ["1.75", "60"]


def test_the_other_checks_still_run_when_a_quantity_has_a_unit(conn, ref):
    invoice = process(conn, ref, **{**STEEL, "total": "1,64,300.00"})
    assert invoice["review_reasons"] == ["totals_mismatch"]
