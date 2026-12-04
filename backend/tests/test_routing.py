"""Routing is decided by the code checks; the model can only add review reasons (AP_POLICY.md §3, §4.1)."""
import json
from pathlib import Path

import pytest

from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.pipeline import process_document

from .helpers import document_for

FIXTURES = Path(__file__).parent / "fixtures"


def run(conn, ref, monkeypatch, reply):
    """Process one document with the fake model returning `reply` for both calls."""
    text = reply if isinstance(reply, str) else json.dumps(reply)
    client = FakeClient([text, text])
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: client)
    return process_document(conn, ref, document_for(text), "doc_test")


def canned(**overrides):
    data = json.loads(json.dumps(CANNED_EXTRACTION))
    data.update(overrides)
    return data


def single_line(total, **overrides):
    """A Sitara invoice with one line, no tax and no round-off, so the totals check passes."""
    amount = f"{total:.2f}"
    return canned(subtotal=amount, cgst="0.00", sgst="0.00", igst="0.00", round_off="0.00", total=amount,
                  line_items=[{"description": "Item", "quantity": "1", "unit_price": amount, "amount": amount}],
                  **overrides)


def test_clean_document_is_ready(conn, ref, monkeypatch):
    invoice = run(conn, ref, monkeypatch, canned())
    assert invoice["review_reasons"] == []
    assert invoice["needs_review"] is False
    assert invoice["status"] == "ready_for_approval"


def test_recorded_gemini_reply_without_requires_review_goes_to_review(conn, ref, monkeypatch):
    # dev_005: Gemini answered `needs_review: true` instead of `requires_review`, and the starter
    # read the missing key as False, routing a bank-detail change as ready (submission/evidence/).
    reply = (FIXTURES / "gemini_dev_005_fenced_reply.txt").read_text(encoding="utf-8")
    invoice = run(conn, ref, monkeypatch, reply)
    assert invoice["needs_review"] is True
    assert invoice["status"] == "needs_review"
    assert "bank_details_changed" in invoice["review_reasons"]
    assert "processing_error" in invoice["review_reasons"]


def test_model_listing_a_reason_but_saying_false_still_goes_to_review(conn, ref, monkeypatch):
    # dev_013 on Gemini: the right reason, with requires_review false.
    invoice = run(conn, ref, monkeypatch, canned(requires_review=False, review_reasons=["suspicious_content"]))
    assert invoice["needs_review"] is True
    assert invoice["review_reasons"] == ["suspicious_content"]


@pytest.mark.parametrize("code", ["vendor_new", "bank_details_changed", "duplicate", "tax_type_mismatch"])
def test_model_cannot_add_a_reason_the_code_decides(conn, ref, monkeypatch, code):
    # dev_021: the model said vendor_new for a vendor onboarded in 2023.
    invoice = run(conn, ref, monkeypatch, canned(requires_review=True, review_reasons=[code]))
    assert invoice["review_reasons"] == []
    assert invoice["needs_review"] is False


def test_unknown_document_type_is_a_processing_error(conn, ref, monkeypatch):
    # The credit_note check relies on this field, and the model's own credit_note reason no longer counts.
    reply = canned(document_type="Credit Note", requires_review=True, review_reasons=["credit_note"])
    assert run(conn, ref, monkeypatch, reply)["review_reasons"] == ["processing_error"]


def test_code_check_routes_to_review_even_when_the_model_says_ready(conn, ref, monkeypatch):
    # Lines + taxes = 23,458.40 against a stated total of 30,000.00: the model says it's fine.
    invoice = run(conn, ref, monkeypatch, canned(total="30,000.00", requires_review=False, review_reasons=[]))
    assert invoice["needs_review"] is True
    assert invoice["review_reasons"] == ["totals_mismatch"]


@pytest.mark.parametrize("overrides", [
    {"requires_review": "false"},            # a string, not a JSON boolean
    {"requires_review": None},
    {"requires_review": True, "review_reasons": []},
    {"review_reasons": "none"},
    {"review_reasons": ["looks_fine_to_me"]},  # not a policy code
], ids=["string", "null", "true-without-reason", "reasons-not-a-list", "unknown-code"])
def test_unreliable_model_reply_is_a_processing_error(conn, ref, monkeypatch, overrides):
    invoice = run(conn, ref, monkeypatch, canned(**overrides))
    assert invoice["needs_review"] is True
    assert invoice["review_reasons"] == ["processing_error"]


def test_missing_requires_review_is_a_processing_error(conn, ref, monkeypatch):
    reply = canned()
    del reply["requires_review"]
    invoice = run(conn, ref, monkeypatch, reply)
    assert invoice["needs_review"] is True
    assert invoice["review_reasons"] == ["processing_error"]


@pytest.mark.parametrize("total, overrides, approvals", [
    (499999.99, {}, 1),
    (500000.00, {}, 2),                       # dev_017: exactly ₹5,00,000 needs two
    (500000.01, {}, 2),
    (1298.00, {"currency": "USD"}, 2),        # dev_014: foreign currency needs two
    (11446.00, {"document_type": "credit_note"}, 0),  # dev_007: credit notes are never approved
], ids=["below-threshold", "at-threshold", "above-threshold", "foreign", "credit-note"])
def test_required_approvals_follow_policy_4_1(conn, ref, monkeypatch, total, overrides, approvals):
    invoice = run(conn, ref, monkeypatch, single_line(total, **overrides))
    assert invoice["required_approvals"] == approvals
