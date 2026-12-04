"""Approvals and payments follow AP_POLICY.md §4 on the server, also under double clicks and retries."""
import json
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from ledgerline import db
from ledgerline.api import app
from ledgerline.llm.fake import FakeClient

from .helpers import canned, document_for


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setenv("LEDGERLINE_DB", str(tmp_path / "api.db"))
    return tmp_path / "api.db"


@pytest.fixture
def client(path):
    return TestClient(app)


@pytest.fixture
def upload(client, monkeypatch):
    def _upload(reply=None, **overrides) -> dict:
        data = canned(**overrides)
        text = reply or json.dumps(data)
        monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient([text, text]))
        response = client.post("/api/invoices", files={"file": ("doc.txt", document_for(data).encode(), "text/plain")})
        assert response.status_code == 200
        return response.json()
    return _upload


def five_lakh() -> dict:
    item = {"description": "Press", "quantity": "1", "unit_price": "500000.00", "amount": "500000.00"}
    return dict(line_items=[item], subtotal="500000.00", cgst="0.00", sgst="0.00", round_off="0.00", total="500000.00")


def decide(client, invoice, action="approve", user="kavya", note="", **kwargs):
    return client.post(f"/api/invoices/{invoice['id']}/{action}", json={"user_id": user, "note": note}, **kwargs)


def rows(path, sql):
    with sqlite3.connect(path) as conn:
        return conn.execute(sql).fetchall()


def payments(path):
    return rows(path, "SELECT invoice_id, amount FROM payments")


def test_approving_again_never_creates_a_second_payment(client, upload, path):
    invoice = upload()
    first = decide(client, invoice)
    again = decide(client, invoice)  # a double click or a retry gets the same answer
    assert (first.status_code, again.status_code) == (200, 200)
    assert first.json() == again.json()
    assert decide(client, invoice, user="anita").status_code == 409  # somebody else is told it's already done
    assert payments(path) == [(invoice["id"], "23458.00")]


def test_one_person_approving_twice_counts_once(client, upload, path):
    invoice = upload(**five_lakh())
    assert invoice["required_approvals"] == 2
    assert decide(client, invoice, user="kavya").json()["approvals"] == 1
    for same_person in ("kavya", " Kavya "):
        result = decide(client, invoice, user=same_person).json()
        assert (result["approvals"], result["status"]) == (1, "ready_for_approval")
    assert payments(path) == []
    assert decide(client, invoice, user="sunil").json()["status"] == "approved"
    assert payments(path) == [(invoice["id"], "500000.00")]


def test_simultaneous_clicks_create_one_payment(client, upload, path):
    invoice = upload()
    barrier, statuses = threading.Barrier(8), []

    def click(user):
        barrier.wait()
        statuses.append(decide(client, invoice, user=user).status_code)

    threads = [threading.Thread(target=click, args=(f"user{i % 4}",)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert set(statuses) <= {200, 409} and 200 in statuses
    assert len(payments(path)) == 1


def test_database_refuses_a_second_payment(client, upload, path):
    invoice = upload()
    decide(client, invoice)
    with pytest.raises(sqlite3.IntegrityError):
        rows(path, f"INSERT INTO payments (invoice_id, amount) VALUES ({invoice['id']}, '23458.00')")


def test_database_that_already_holds_a_double_payment_still_opens(path):
    # Treasury caught one, so a production database can contain them.
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE payments (id INTEGER PRIMARY KEY, invoice_id INTEGER, amount REAL);"
                           "INSERT INTO payments (invoice_id, amount) VALUES (1, 10), (1, 10);")
    db.connect(str(path)).close()


def refused(response, word):
    assert response.status_code in (400, 409), response.text
    assert word in response.json()["detail"].lower()


def test_credit_note_cannot_be_approved(client, upload, path):
    refused(decide(client, upload(document_type="credit_note"), note="ok"), "credit note")
    assert payments(path) == []


def test_duplicate_cannot_be_approved_but_can_be_rejected(client, upload, path):
    upload()
    copy = upload()
    assert copy["review_reasons"] == ["duplicate"]
    refused(decide(client, copy, note="ok"), "duplicate")
    assert decide(client, copy, "reject").json()["status"] == "rejected"
    assert payments(path) == []


def test_document_that_failed_processing_cannot_be_approved(client, upload, path):
    # It has no total: there is no amount to approve. It may be ₹5,00,000 or more, so it asks for two approvals.
    failed = upload(reply="not json")
    assert failed["required_approvals"] == 2
    refused(decide(client, failed, note="ok"), "total")
    assert payments(path) == []


def test_reviewed_document_needs_a_note(client, upload, path):
    invoice = upload(bank_account="50200012349999")
    assert invoice["review_reasons"] == ["bank_details_changed"]
    for blank in ("", "   "):
        refused(decide(client, invoice, note=blank), "note")
    assert payments(path) == []
    assert decide(client, invoice, note="Called the vendor").json()["status"] == "approved"


def test_approver_must_be_named(client, upload):
    refused(decide(client, upload(), user="  "), "user")


def test_rejected_invoice_cannot_be_approved_and_approved_cannot_be_rejected(client, upload, path):
    rejected = upload()
    decide(client, rejected, "reject", note="wrong PO")
    refused(decide(client, rejected, note="ok"), "rejected")
    assert payments(path) == []

    approved = upload(invoice_number="SIS/26-27/0099")
    decide(client, approved)
    refused(decide(client, approved, "reject"), "approved")


def test_every_decision_is_in_the_audit_log_once(client, upload, path):
    first, second = upload(), upload(invoice_number="SIS/26-27/0099")
    decide(client, first, user="kavya", note="ok")
    decide(client, first, user="kavya", note="ok")
    decide(client, second, "reject", user="sunil", note="wrong PO")
    decide(client, second, "reject", user="sunil", note="wrong PO")
    log = rows(path, "SELECT invoice_id, document_id, action, user_id, note, created_at IS NOT NULL FROM audit_log")
    assert log == [(first["id"], "doc", "approve", "kavya", "ok", 1), (second["id"], "doc", "reject", "sunil", "wrong PO", 1)]


def test_another_organisation_cannot_see_or_decide(client, upload, path):
    invoice = upload()
    other = {"headers": {"X-Org-Id": "other-org"}}
    assert client.get(f"/api/invoices/{invoice['id']}", **other).status_code == 404
    assert decide(client, invoice, **other).status_code == 404
    assert decide(client, invoice, "reject", **other).status_code == 404
    assert payments(path) == []


def test_unknown_invoice_is_404(client):
    assert decide(client, {"id": 999}).status_code == 404
    assert decide(client, {"id": 999}, "reject").status_code == 404
