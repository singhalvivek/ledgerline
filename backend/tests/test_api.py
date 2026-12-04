import sqlite3

import pytest
from fastapi.testclient import TestClient

from ledgerline.api import app
from ledgerline.llm.fake import FakeClient

from .helpers import document_for


@pytest.fixture
def client(tmp_path, monkeypatch, fake_llm):
    monkeypatch.setenv("LEDGERLINE_DB", str(tmp_path / "api.db"))
    return TestClient(app)


def test_upload_list_get_approve(client):
    uploaded = client.post("/api/invoices", files={"file": ("dev_001.txt", document_for().encode(), "text/plain")})
    assert uploaded.status_code == 200
    invoice_id = uploaded.json()["id"]

    listed = client.get("/api/invoices").json()
    assert [row["id"] for row in listed] == [invoice_id]

    detail = client.get(f"/api/invoices/{invoice_id}").json()
    assert detail["invoice_number"] == "SIS/26-27/0042"

    approved = client.post(f"/api/invoices/{invoice_id}/approve", json={"user_id": "kavya", "note": "ok"})
    assert approved.json()["status"] == "approved"


def test_stats_counts_processed_documents(client):
    client.post("/api/invoices", files={"file": ("a.txt", b"text", "text/plain")})
    assert client.get("/api/stats").json()["invoices_processed"] == 1


def test_api_still_sends_amounts_as_json_numbers(client):
    # The review UI formats numbers, not strings.
    uploaded = client.post("/api/invoices", files={"file": ("a.txt", b"text", "text/plain")}).json()
    detail = client.get(f"/api/invoices/{uploaded['id']}").json()
    listed = client.get("/api/invoices").json()[0]
    for value in (uploaded["total"], detail["total"], listed["total"]):
        assert isinstance(value, (int, float)) and value == 23458
    assert isinstance(detail["line_items"][0]["amount"], (int, float))


def test_document_without_a_total_never_becomes_a_payment(client, monkeypatch, tmp_path):
    # A processing_error has no total, so there is nothing to approve.
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: FakeClient(["not json"]))
    failed = client.post("/api/invoices", files={"file": ("a.txt", b"text", "text/plain")}).json()
    assert failed["total"] is None
    response = client.post(f"/api/invoices/{failed['id']}/approve", json={"user_id": "kavya", "note": "ok"})
    assert response.status_code == 409
    with sqlite3.connect(tmp_path / "api.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 0


def test_uploaded_file_that_is_not_utf8_is_stored_as_a_processing_error(client):
    content = "Invoice from Café Tools, total £100".encode("latin-1")
    response = client.post("/api/invoices", files={"file": ("a.txt", content, "text/plain")})
    assert response.status_code == 200
    assert response.json()["review_reasons"] == ["processing_error"]
    assert response.json()["status"] == "needs_review"
    assert len(client.get("/api/invoices").json()) == 1
