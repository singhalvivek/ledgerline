import json
from datetime import date
from decimal import Decimal

import pytest

from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.models import Invoice, LineItem
from ledgerline.pipeline import process_document
from ledgerline.validation import check_duplicate, check_tax_type, check_totals, is_valid_gstin, run_checks

from .helpers import document_for

SITARA_GSTIN = "27AAKCS4821M1ZW"
NARMADA_GSTIN = "24AAOFN2207Q1ZX"


def exact(value):
    """Let the tests write amounts as 118.0 while the code gets exact decimals."""
    return Decimal(str(value)) if isinstance(value, float) else value


def make_invoice(**overrides) -> Invoice:
    fields = dict(
        document_type="invoice",
        supplier_name="Sitara Industrial Supplies Pvt. Ltd.",
        supplier_gstin=SITARA_GSTIN,
        invoice_number="SIS/26-27/0042",
        invoice_date=date(2026, 4, 25),
        currency="INR",
        subtotal=100.0,
        cgst=9.0,
        sgst=9.0,
        igst=0.0,
        round_off=0.0,
        total=118.0,
        bank_account=None,
        ifsc=None,
        po_number=None,
        notes=None,
        line_items=[LineItem("Widget", 1.0, 100.0, 100.0)],
    )
    fields.update(overrides)
    fields["line_items"] = [LineItem(i.description, *map(exact, (i.quantity, i.unit_price, i.amount)))
                            for i in fields["line_items"]]
    return Invoice(**{name: exact(value) for name, value in fields.items()})


def test_valid_gstin_accepted():
    assert is_valid_gstin(SITARA_GSTIN)


def test_short_gstin_rejected():
    assert not is_valid_gstin("27AAKCS4821M")


def test_missing_gstin_rejected():
    assert not is_valid_gstin(None)


def test_intra_state_cgst_sgst_is_fine():
    # Sitara is in Maharashtra (27), like the buyer: CGST + SGST is the correct tax type.
    assert check_tax_type(make_invoice()) == []


def test_intra_state_igst_is_a_mismatch():
    assert check_tax_type(make_invoice(cgst=0.0, sgst=0.0, igst=18.0)) == ["tax_type_mismatch"]


def test_inter_state_igst_is_fine():
    invoice = make_invoice(supplier_gstin=NARMADA_GSTIN, cgst=0.0, sgst=0.0, igst=18.0)
    assert check_tax_type(invoice) == []


def test_totals_match():
    assert check_totals(make_invoice()) == []


def test_totals_mismatch_detected():
    assert check_totals(make_invoice(total=150.0)) == ["totals_mismatch"]


def test_totals_include_round_off():
    # 100 + 9 + 9 - 1.50 = 116.50: a match once round-off is counted (it is 1.50 off without it).
    assert check_totals(make_invoice(round_off=-1.50, total=116.50)) == []


def test_totals_difference_of_exactly_one_rupee_is_within_tolerance():
    assert check_totals(make_invoice(total=119.00)) == []


def test_totals_small_paise_difference_is_within_tolerance():
    # Like dev_001: lines + taxes = 23458.40, round-off -0.40, total 23458.00.
    invoice = make_invoice(line_items=[LineItem("Bolts", 12.0, 1450.0, 17400.0), LineItem("Washers", 4.0, 620.0, 2480.0)],
                           cgst=1789.20, sgst=1789.20, round_off=-0.40, total=23458.00)
    assert check_totals(invoice) == []


def test_totals_difference_over_one_rupee_is_a_mismatch():
    assert check_totals(make_invoice(total=119.01)) == ["totals_mismatch"]


def test_duplicate_of_paid_invoice(conn, ref):
    invoice = make_invoice(invoice_number="SIS/26-27/0018")
    assert check_duplicate(conn, ref, invoice) == ["duplicate"]


def test_new_invoice_is_not_a_duplicate(conn, ref):
    assert check_duplicate(conn, ref, make_invoice()) == []


def set_onboarded_on(ref, value):
    sitara = next(v for v in ref.vendors if v["gstin"] == SITARA_GSTIN)
    sitara["onboarded_on"] = value


def test_clean_invoice_has_no_reasons(conn, ref):
    assert run_checks(conn, ref, make_invoice()) == []


def test_credit_note_is_flagged(conn, ref):
    assert "credit_note" in run_checks(conn, ref, make_invoice(document_type="credit_note"))


@pytest.mark.parametrize("currency", ["USD", "EUR"])
def test_foreign_currency_is_flagged(conn, ref, currency):
    assert "foreign_currency" in run_checks(conn, ref, make_invoice(currency=currency))


@pytest.mark.parametrize("onboarded_on, is_new", [
    ("2026-02-01", True),    # 83 days before the 2026-04-25 invoice
    ("2026-01-26", True),    # 89 days: fewer than 90
    ("2026-01-25", False),   # exactly 90 days: not new
    ("2026-05-01", True),    # onboarded after the invoice date
    ("2023-02-10", False),   # Sitara's real onboarding date
])
def test_vendor_new_within_90_days(conn, ref, onboarded_on, is_new):
    set_onboarded_on(ref, onboarded_on)
    assert ("vendor_new" in run_checks(conn, ref, make_invoice())) is is_new


def test_unreadable_onboarding_date_is_a_processing_error(conn, ref):
    set_onboarded_on(ref, "10/02/2023")
    assert "processing_error" in run_checks(conn, ref, make_invoice())


# --- Vendor identity (policy §1: domestic by GSTIN alone, foreign by name) ---

def test_known_name_with_another_gstin_is_an_unknown_vendor(conn, ref):
    # dev_010: "Orion Fasteners" with a GSTIN that isn't Orion's.
    assert "vendor_unknown" in run_checks(conn, ref, make_invoice(supplier_gstin="27AAPFU0939F1ZV"))


def test_domestic_vendor_is_found_by_gstin_whatever_the_printed_name(conn, ref):
    invoice = make_invoice(supplier_name="SITARA INDL. SUPPLIES", supplier_gstin=" 27aakcs4821m1zw ")
    assert "vendor_unknown" not in run_checks(conn, ref, invoice)


def test_domestic_document_without_gstin_is_an_unknown_vendor(conn, ref):
    assert "vendor_unknown" in run_checks(conn, ref, make_invoice(supplier_gstin=None))


def test_foreign_vendor_is_found_by_name_ignoring_case_and_punctuation(conn, ref):
    invoice = make_invoice(currency="USD", supplier_gstin=None, supplier_name="CLOUD NIMBUS, INC")
    assert "vendor_unknown" not in run_checks(conn, ref, invoice)


# --- GSTIN checksum (policy Appendix A) ---

def test_policy_worked_example_is_valid():
    assert is_valid_gstin("27AAPFU0939F1ZV")


@pytest.mark.parametrize("gstin", [
    "27AAPFU0939F1ZW",    # wrong check character
    "06AAEFO3690B1ZL",    # dev_010: one digit away from Orion Fasteners' real 06AAEFO3390B1ZL
    "27AAPFU0939F1ZV9",   # an extra character
])
def test_gstin_with_a_wrong_check_character_or_length_is_invalid(gstin):
    assert not is_valid_gstin(gstin)


def test_every_gstin_in_the_vendor_master_is_valid(ref):
    assert [v["gstin"] for v in ref.vendors if v["gstin"] and not is_valid_gstin(v["gstin"])] == []


# --- Fields the other checks can't work without ---

@pytest.mark.parametrize("field", ["invoice_number", "invoice_date", "total"])
def test_missing_key_field_is_a_processing_error(conn, ref, field):
    assert "processing_error" in run_checks(conn, ref, make_invoice(**{field: None}))


# --- Duplicates (policy §3: same supplier key, normalized number and financial year; not credit notes) ---

PAID = "SIS/26-27/0018"  # Sitara, 2026-04-02, in paid_invoices.csv


@pytest.mark.parametrize("number", ["SIS / 26-27 / 0018", "sis-26-27-0018", "SIS.26.27#0018"])
def test_duplicate_is_found_however_the_number_is_printed(conn, ref, number):  # dev_015
    assert check_duplicate(conn, ref, make_invoice(invoice_number=number)) == ["duplicate"]


def test_duplicate_is_found_by_gstin_when_the_name_is_printed_differently(conn, ref):
    invoice = make_invoice(invoice_number=PAID, supplier_name="Sitara Indl. Supplies")
    assert check_duplicate(conn, ref, invoice) == ["duplicate"]


def test_leading_zeros_in_the_number_are_significant(conn, ref):
    assert check_duplicate(conn, ref, make_invoice(invoice_number="SIS/26-27/18")) == []


@pytest.mark.parametrize("invoice_date, expected", [
    (date(2026, 3, 31), ["duplicate"]),  # FY 2025-26, like the paid invoice of 2025-06-10
    (date(2026, 4, 1), []),              # FY 2026-27: the vendor restarted its numbering (dev_016)
])
def test_same_number_is_a_duplicate_only_in_the_same_financial_year(conn, ref, invoice_date, expected):
    invoice = make_invoice(supplier_name="Malwa Steel Traders", supplier_gstin="23AAHFM7702K1Z9",
                           invoice_number="0007", invoice_date=invoice_date)
    assert check_duplicate(conn, ref, invoice) == expected


def test_credit_note_is_not_checked_for_duplicates(conn, ref):
    invoice = make_invoice(document_type="credit_note", invoice_number=PAID)
    assert check_duplicate(conn, ref, invoice) == []


def test_foreign_duplicate_is_found_by_name(conn, ref):
    invoice = make_invoice(currency="USD", supplier_gstin=None, supplier_name="CloudNimbus, Inc",
                           invoice_number="CN-2026-03288", invoice_date=date(2026, 3, 3))
    assert check_duplicate(conn, ref, invoice) == ["duplicate"]


def test_second_copy_in_the_same_batch_is_a_duplicate_but_not_of_a_credit_note(conn, ref, monkeypatch):
    def process(document_id, **overrides):
        reply = json.dumps({**CANNED_EXTRACTION, **overrides})
        monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([reply, reply]))
        return process_document(conn, ref, document_for(reply), document_id)["review_reasons"]

    assert process("a", document_type="credit_note") == ["credit_note"]
    assert process("b") == []
    assert process("c", invoice_number="SIS 26-27 0042", supplier_name="Sitara") == ["duplicate"]


# --- Bank details (policy §3: account digits-only, IFSC case-insensitive) ---
# Sitara on file: 50200012345678 / ZEPH0001234

@pytest.mark.parametrize("account, ifsc", [
    ("50200012349999", "ZEPH0001234"),   # dev_024: new account, same branch
    ("50200012349999", None),
    ("50200012345678", "ORBK0002211"),
    (None, "ORBK0002211"),
    ("**********9999", "ZEPH0001234"),   # masked, and the visible digits differ
    ("5020******", "ZEPH0001234"),       # masked so that nothing can be confirmed
])
def test_changed_bank_details_are_flagged(conn, ref, account, ifsc):
    assert run_checks(conn, ref, make_invoice(bank_account=account, ifsc=ifsc)) == ["bank_details_changed"]


@pytest.mark.parametrize("account, ifsc", [
    ("5020 0012 3456 78", "zeph0001234"),
    ("5020-0012-345678", None),
    ("*********45678", "ZEPH0001234"),   # dev_013: the model masked the account it was asked to copy
    (None, None),
])
def test_same_bank_details_are_not_flagged(conn, ref, account, ifsc):
    assert run_checks(conn, ref, make_invoice(bank_account=account, ifsc=ifsc)) == []


def test_bank_details_are_not_compared_for_an_unknown_vendor(conn, ref):
    invoice = make_invoice(supplier_gstin="27AAPFU0939F1ZV", bank_account="123456789", ifsc="ORBK0002211")
    assert run_checks(conn, ref, invoice) == ["vendor_unknown"]


def test_bank_details_shown_when_none_are_on_file_are_flagged(conn, ref):
    invoice = make_invoice(currency="USD", supplier_gstin=None, supplier_name="CloudNimbus Inc.", cgst=0.0, sgst=0.0,
                           total=100.0, bank_account="123456789")
    assert run_checks(conn, ref, invoice) == ["foreign_currency", "bank_details_changed"]


# --- Tax type: domestic documents only, against the buyer in the reference data ---

def test_foreign_document_has_no_tax_type_check(conn, ref):
    # An Indian vendor billing in USD (like disp_03), with a tax line that would be wrong on an INR invoice.
    invoice = make_invoice(currency="USD", igst=18.0, cgst=0.0, sgst=0.0)
    assert run_checks(conn, ref, invoice) == ["foreign_currency"]


def test_tax_type_uses_the_buyer_state_from_the_reference_data(conn, ref):
    ref.buyer = {**ref.buyer, "state_code": "29"}
    assert run_checks(conn, ref, make_invoice()) == ["tax_type_mismatch"]


def test_another_organisations_invoice_is_not_a_duplicate(conn, ref, monkeypatch):
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient())

    def process(document_id, org_id):
        return process_document(conn, ref, document_for(), document_id, org_id=org_id)["review_reasons"]

    assert process("a", "other-org") == []
    assert process("b", "meridian") == []
    assert process("c", "meridian") == ["duplicate"]
