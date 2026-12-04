"""Part 4B: one other model, tried once, when the main model fails after its retries or its reply fails validation.

Off unless LLM_FALLBACK_MODEL is set. "Fails validation" means the document would go to review as
`processing_error`: the reply isn't JSON, a value isn't in the document, a required field is missing, and so on.
A real review reason never calls the fallback, and the fallback's reply goes through the same code checks.
"""
import json

import pytest
from fastapi.testclient import TestClient

from ledgerline import cli, extraction, masking
from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.llm.openai_compat import OpenAICompatClient
from ledgerline.pipeline import process_document

from .helpers import canned, document_for

GOOD = json.dumps(CANNED_EXTRACTION)


class Down:
    """A provider that has failed every retry."""

    model = "main"

    def __init__(self):
        self.calls = 0

    def complete(self, system, prompt, max_tokens=2000):
        self.calls += 1
        raise RuntimeError("HTTP 503 on attempt 4 of 4")


def run(conn, ref, main, fallback, reply=None):
    """The canned document (or one containing every value of `reply`), read by `main`, then `fallback` if needed."""
    return process_document(conn, ref, document_for(reply), "doc", client=main, fallback=fallback)


def test_without_a_fallback_an_outage_goes_to_review(conn, ref):
    invoice = run(conn, ref, Down(), None)
    assert invoice["review_reasons"] == ["processing_error"]


def test_an_outage_after_retries_is_answered_by_the_fallback(conn, ref):
    main, fallback = Down(), FakeClient(model="fallback")
    invoice = run(conn, ref, main, fallback)
    assert invoice["review_reasons"] == []
    assert invoice["total"] == pytest.approx(23458)
    assert (main.calls, len(fallback.calls)) == (1, 1)
    assert invoice["usage"]["llm_calls"] == 1  # the failed call returned nothing to pay for


def test_a_reply_that_is_not_json_is_answered_by_the_fallback(conn, ref):
    fallback = FakeClient(model="fallback")
    invoice = run(conn, ref, FakeClient(["not json"], model="main"), fallback)
    assert invoice["review_reasons"] == []
    assert invoice["usage"]["llm_calls"] == 2  # both replies were paid for


def test_a_reply_with_a_value_not_in_the_document_is_answered_by_the_fallback(conn, ref):
    misread = json.dumps(canned(invoice_number="SIS/26-27/0043"))
    invoice = run(conn, ref, FakeClient([misread], model="main"), FakeClient(model="fallback"))
    assert invoice["review_reasons"] == []
    assert invoice["invoice_number"] == "SIS/26-27/0042"


def test_the_fallback_is_tried_once_and_the_main_reading_kept_if_it_fails_too(conn, ref):
    misread = json.dumps(canned(invoice_number="SIS/26-27/0043"))
    fallback = FakeClient(["not json"], model="fallback")
    invoice = run(conn, ref, FakeClient([misread], model="main"), fallback)
    assert invoice["review_reasons"] == ["processing_error"]
    assert len(fallback.calls) == 1
    assert invoice["invoice_number"] == "SIS/26-27/0043"  # the reviewer still sees what the main model read
    assert invoice["usage"]["llm_calls"] == 2


def test_a_good_reply_never_calls_the_fallback(conn, ref):
    fallback = FakeClient(model="fallback")
    assert run(conn, ref, FakeClient(model="main"), fallback)["review_reasons"] == []
    assert fallback.calls == []


def test_a_real_review_reason_never_calls_the_fallback(conn, ref):
    # A changed IFSC is a finding about the document, not a failed reading: a second model mustn't get a vote.
    changed = canned(ifsc="ZEPH0009999")
    fallback = FakeClient(model="fallback")
    invoice = run(conn, ref, FakeClient([json.dumps(changed)], model="main"), fallback, reply=changed)
    assert invoice["review_reasons"] == ["bank_details_changed"]
    assert fallback.calls == []


def test_nothing_is_sent_to_the_fallback_when_masking_refuses(conn, ref, monkeypatch):
    def refuse(*args):
        raise masking.AccountLeak("nothing was sent")
    monkeypatch.setattr(masking, "check_safe_to_send", refuse)
    main, fallback = FakeClient(model="main"), FakeClient(model="fallback")
    assert run(conn, ref, main, fallback)["review_reasons"] == ["processing_error"]
    assert (main.calls, fallback.calls) == ([], [])


# --- configuration --------------------------------------------------------------------------------------------------

def test_no_fallback_unless_a_model_is_set(monkeypatch):
    from ledgerline.llm import get_fallback_client
    monkeypatch.delenv("LLM_FALLBACK_MODEL", raising=False)
    assert get_fallback_client() is None


def test_the_fallback_uses_the_main_provider_unless_told_otherwise(monkeypatch):
    from ledgerline.llm import get_fallback_client
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setenv("LLM_FALLBACK_MODEL", "gemini-3.5-flash")
    monkeypatch.delenv("LLM_FALLBACK_PROVIDER", raising=False)
    fallback = get_fallback_client()
    assert isinstance(fallback, OpenAICompatClient)
    assert fallback.model == "gemini-3.5-flash"


def test_the_fallback_can_use_another_provider(monkeypatch):
    from ledgerline.llm import get_fallback_client
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setenv("LLM_FALLBACK_MODEL", "any")
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "fake")
    assert isinstance(get_fallback_client(), FakeClient)


# --- batch command and API ------------------------------------------------------------------------------------------

def test_batch_saves_the_fallback_replies_and_replays_them(tmp_path, monkeypatch):
    docs = tmp_path / "in"
    docs.mkdir()
    (docs / "a.txt").write_text(document_for(), encoding="utf-8")
    monkeypatch.setattr(extraction, "get_client", lambda: FakeClient(["not json"], model="main"))
    monkeypatch.setattr(extraction, "get_fallback_client", lambda: FakeClient(model="fallback"))
    live = tmp_path / "live.jsonl"
    cli.main(["predict", "--input", str(docs), "--output", str(live)])
    assert json.loads(live.read_text(encoding="utf-8"))["review_reasons"] == []
    assert (tmp_path / "live.jsonl.replies.fallback").exists()

    def no_provider():
        raise AssertionError("replay must not create a provider client")
    monkeypatch.setattr(extraction, "get_client", no_provider)
    monkeypatch.setattr(extraction, "get_fallback_client", no_provider)
    again = tmp_path / "again.jsonl"
    cli.main(["predict", "--input", str(docs), "--output", str(again), "--replay", f"{live}.replies"])
    assert again.read_text(encoding="utf-8") == live.read_text(encoding="utf-8")


def test_an_upload_uses_the_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LEDGERLINE_DB", str(tmp_path / "api.db"))
    monkeypatch.setattr(extraction, "get_client", lambda: FakeClient(["not json"], model="main"))
    monkeypatch.setattr(extraction, "get_fallback_client", lambda: FakeClient(model="fallback"))
    from ledgerline.api import app
    uploaded = TestClient(app).post("/api/invoices", files={"file": ("a.txt", document_for().encode(), "text/plain")})
    assert uploaded.json()["review_reasons"] == []
