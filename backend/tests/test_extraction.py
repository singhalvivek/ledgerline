from pathlib import Path

import pytest

from ledgerline import extraction
from ledgerline.llm.fake import FakeClient

FIXTURES = Path(__file__).parent / "fixtures"
# Recorded reply from gemini-3.5-flash-lite to the starter's extraction prompt for dev_005
# (see submission/evidence/starter/). Gemini wraps the JSON in a ```json fence.
GEMINI_FENCED = (FIXTURES / "gemini_dev_005_fenced_reply.txt").read_text(encoding="utf-8")


def test_extract_accepts_gemini_fenced_reply(monkeypatch, ref):
    client = FakeClient([GEMINI_FENCED, GEMINI_FENCED])
    monkeypatch.setattr("ledgerline.extraction.get_client", lambda: client)

    data, responses = extraction.extract("any document", ref)

    assert data["invoice_number"] == "VL/0931"
    assert data["total"] == "141600.00"
    assert len(responses) == 2


@pytest.mark.parametrize("text", [
    '{"a": 1}',
    '```json\n{"a": 1}\n```',
    '```\n{"a": 1}\n```',
    '  ```json\n{"a": 1}\n```  \n',
])
def test_parse_json_reply_plain_and_fenced(text):
    assert extraction.parse_json_reply(text) == {"a": 1}


def test_parse_json_reply_still_rejects_non_json():
    with pytest.raises(ValueError):
        extraction.parse_json_reply("Sorry, I can't help with that.")
