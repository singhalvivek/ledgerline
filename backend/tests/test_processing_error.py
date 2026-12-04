"""A document that can't be processed still gets a line, as processing_error (OUTPUT_CONTRACT.md)."""
import json

import pytest

from ledgerline import cli
from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.pipeline import process_document

from .helpers import document_for

GOOD = json.dumps(CANNED_EXTRACTION)


class DownClient:
    def complete(self, system, prompt, max_tokens=2000):
        raise RuntimeError("503 Service Unavailable")


def use(monkeypatch, client):
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: client)


def predict(tmp_path, files: dict[str, bytes]) -> list[dict]:
    folder = tmp_path / "in"
    folder.mkdir()
    for name, content in files.items():
        (folder / name).write_bytes(content)
    output = tmp_path / "out.jsonl"
    cli.main(["predict", "--input", str(folder), "--output", str(output)])
    return [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]


def assert_processing_error(row):
    assert row["needs_review"] is True
    assert row["review_reasons"] == ["processing_error"]


def test_unparseable_reply_keeps_its_line_and_the_batch_continues(tmp_path, monkeypatch):
    use(monkeypatch, FakeClient(["Sorry, I can't help.", GOOD, GOOD]))
    rows = predict(tmp_path, {"a.txt": b"one", "b.txt": document_for(GOOD).encode()})
    assert [row["document_id"] for row in rows] == ["a", "b"]
    assert_processing_error(rows[0])
    assert rows[1]["needs_review"] is False


def test_provider_outage_writes_a_line_for_every_document(tmp_path, monkeypatch):
    use(monkeypatch, DownClient())
    rows = predict(tmp_path, {"a.txt": b"one", "b.eml": b"two", "c.json": b"{}"})
    assert [row["document_id"] for row in rows] == ["a", "b", "c"]
    for row in rows:
        assert_processing_error(row)


def test_file_that_is_not_utf8_gets_a_line(tmp_path, monkeypatch):
    use(monkeypatch, FakeClient())
    rows = predict(tmp_path, {"a.txt": b"Total \xff\xfe 100"})
    assert_processing_error(rows[0])


@pytest.mark.parametrize("replies, calls", [(["not json"], 1), ([GOOD, "not json"], 2)])
def test_calls_made_before_the_failure_are_still_counted(conn, ref, monkeypatch, replies, calls):
    use(monkeypatch, FakeClient(replies))
    invoice = process_document(conn, ref, "text", "doc")
    assert_processing_error(invoice)
    assert invoice["usage"]["llm_calls"] == calls
    assert invoice["usage"]["input_tokens"] > 0


@pytest.mark.parametrize("reply", [
    "[]",                                                           # valid JSON, not an object
    json.dumps({**CANNED_EXTRACTION, "line_items": ["a bolt"]}),    # items that aren't objects
    json.dumps({**CANNED_EXTRACTION, "supplier_name": {"a": "b"}}),  # a value SQLite can't store
], ids=["not-an-object", "bad-line-items", "unstorable-value"])
def test_wrongly_shaped_reply_is_a_processing_error(conn, ref, monkeypatch, reply):
    use(monkeypatch, FakeClient([reply, reply]))
    invoice = process_document(conn, ref, "original text", "doc")
    assert_processing_error(invoice)
    assert invoice["status"] == "needs_review"
    assert invoice["raw_text"] == "original text"
    assert conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 1
