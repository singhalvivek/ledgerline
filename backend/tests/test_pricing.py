"""The cost shown must match the provider's bill. The starter's was 1,000 times too low (docs/STAKEHOLDER_THREAD.md)."""
import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from ledgerline import db
from ledgerline.api import app
from ledgerline.cli import to_contract
from ledgerline.llm import openai_compat
from ledgerline.llm.base import LLMResponse
from ledgerline.llm.openai_compat import OpenAICompatClient
from ledgerline.llm.pricing import cost_usd
from ledgerline.pipeline import process_document

from .helpers import canned, document_for

MILLION = 1_000_000


class Client:
    def __init__(self, model, text=None, tokens=(3000, 400)):
        self.model, self.text, self.tokens = model, text if text is not None else json.dumps(canned()), tokens

    def complete(self, system, prompt, max_tokens=2000):
        return LLMResponse(self.text, self.model, *self.tokens, 5)


@pytest.mark.parametrize("model, input_price, output_price", [
    ("claude-opus-5-5", 4.00, 20.00),
    ("claude-sonnet-5-5", 2.00, 10.00),
    ("claude-haiku-5-5", 0.10, 0.50),
    ("claude-opus-4-5", 5.00, 25.00),
    ("claude-sonnet-4-5", 3.00, 15.00),
    ("gpt-4o-mini", 0.15, 0.60),
    ("gemini-3.5-flash-lite", 0.30, 2.50),
])
def test_prices_are_the_published_ones_per_million_tokens(model, input_price, output_price):
    assert cost_usd(model, MILLION, 0) == pytest.approx(input_price)
    assert cost_usd(model, 0, MILLION) == pytest.approx(output_price)


def test_a_documents_cost_in_rupees(conn, ref):
    invoice = process_document(conn, ref, document_for(), "a", client=Client("gemini-3.5-flash-lite"))
    # (3000 x $0.30 + 400 x $2.50) / 1,000,000 = $0.0019, at 88 rupees
    assert invoice["usage"]["cost_inr"] == pytest.approx(0.1672)


def test_a_failed_document_still_costs_what_its_call_cost(conn, ref):
    invoice = process_document(conn, ref, "x", "a", client=Client("gemini-3.5-flash-lite", "not json"))
    assert invoice["review_reasons"] == ["processing_error"]
    assert invoice["usage"]["cost_inr"] == pytest.approx(0.1672)


def test_an_unknown_price_is_not_shown_as_free(conn, ref, monkeypatch):
    monkeypatch.delenv("LLM_USD_PER_MTOK", raising=False)
    invoice = process_document(conn, ref, document_for(), "a", client=Client("brand-new-model"))
    assert invoice["usage"]["cost_inr"] is None
    assert json.loads(json.dumps(to_contract(invoice)))["usage"]["cost_inr"] is None


def test_the_price_of_an_unlisted_model_can_be_set(monkeypatch):
    monkeypatch.setenv("LLM_USD_PER_MTOK", "1.5,6")
    assert cost_usd("brand-new-model", MILLION, MILLION) == pytest.approx(7.5)
    assert cost_usd("gpt-4o-mini", MILLION, 0) == pytest.approx(0.15)  # the list wins


def test_dashboard_says_how_many_calls_have_no_price(tmp_path, monkeypatch, ref):
    monkeypatch.delenv("LLM_USD_PER_MTOK", raising=False)
    monkeypatch.setenv("LEDGERLINE_DB", str(tmp_path / "api.db"))
    conn = db.connect(str(tmp_path / "api.db"))
    process_document(conn, ref, document_for(), "a", client=Client("gemini-3.5-flash-lite"))
    process_document(conn, ref, "x", "b", client=Client("brand-new-model"))
    stats = TestClient(app).get("/api/stats").json()
    assert stats["llm_calls_without_a_price"] == 1
    assert stats["llm_cost_inr"] == pytest.approx(0.17)
    # The average is over the documents whose cost is known, so the unpriced one doesn't halve it.
    assert stats["avg_llm_cost_per_invoice_inr"] == pytest.approx(0.1672)


def test_costs_stored_at_the_old_prices_are_corrected_once(tmp_path):
    path = str(tmp_path / "old.db")
    db.connect(path).close()
    old = sqlite3.connect(path)
    old.execute("PRAGMA user_version = 0")
    old.execute("INSERT INTO llm_calls (model, input_tokens, output_tokens, cost_usd) "
                "VALUES ('claude-opus-5-5', 1000000, 0, 0.004)")
    old.commit()
    old.close()

    conn = db.connect(path)
    assert conn.execute("SELECT cost_usd FROM llm_calls").fetchone()[0] == pytest.approx(4.0)
    conn.execute("UPDATE llm_calls SET cost_usd = 3.5")  # what it cost then must survive a later price change
    conn.commit()
    conn.close()
    assert db.connect(path).execute("SELECT cost_usd FROM llm_calls").fetchone()[0] == 3.5


def answer(monkeypatch, body):
    monkeypatch.setattr(openai_compat.httpx, "post", lambda url, **kw: httpx.Response(
        200, json=body, request=httpx.Request("POST", url)))
    return OpenAICompatClient("http://llm.test/v1", "key", "model").complete("system", "prompt")


@pytest.mark.parametrize("choices", [[], [{"finish_reason": "content_filter"}], [{"message": {"content": None}}]])
def test_tokens_of_a_reply_without_text_are_still_counted(monkeypatch, choices):
    usage = {"prompt_tokens": 3000, "completion_tokens": 0, "total_tokens": 3000}
    reply = answer(monkeypatch, {"choices": choices, "usage": usage})
    assert (reply.text, reply.input_tokens) == ("", 3000)


def test_thinking_tokens_left_out_of_completion_tokens_are_billed_as_output(monkeypatch):
    usage = {"prompt_tokens": 3000, "completion_tokens": 400, "total_tokens": 4100}
    reply = answer(monkeypatch, {"choices": [{"message": {"content": "{}"}}], "usage": usage})
    assert reply.output_tokens == 1100
