"""Quantities printed with a unit, and bank accounts printed in groups. The documents are made up for these tests."""
import json

import pytest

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


@pytest.mark.parametrize("printed", ["5020 0012 3456 78", "50200 01234 5678", "5020 0012 3456 78"])
def test_the_bank_account_is_written_without_spaces(conn, ref, printed):
    invoice = process(conn, ref, bank_account=printed)
    assert to_contract(invoice)["bank_account"] == "50200012345678"
    assert invoice["review_reasons"] == []
    assert printed in invoice["raw_text"]  # the document itself is kept as it came


def test_a_changed_account_printed_in_groups_is_still_flagged(conn, ref):
    invoice = process(conn, ref, bank_account="9182 7364 5546")
    assert invoice["bank_account"] == "918273645546"
    assert invoice["review_reasons"] == ["bank_details_changed"]


def test_no_bank_account_stays_empty(conn, ref):
    assert process(conn, ref, bank_account=None, ifsc=None)["bank_account"] is None
