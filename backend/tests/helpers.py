"""Shared by the tests."""
import json

from ledgerline.extraction import parse_json_reply
from ledgerline.llm.fake import CANNED_EXTRACTION


def document_for(reply: dict | str | None = None) -> str:
    """A document that contains every value in the model's reply, so nothing in the reply looks invented."""
    if reply is None:
        reply = CANNED_EXTRACTION
    if isinstance(reply, str):
        reply = parse_json_reply(reply)

    def values(node):
        if isinstance(node, dict):
            return [v for key, child in node.items() if key not in ("requires_review", "review_reasons")
                    for v in values(child)]
        if isinstance(node, list):
            return [v for child in node for v in values(child)]
        return [str(node)]

    return "\n".join(values(reply))


def canned(**overrides) -> dict:
    return {**json.loads(json.dumps(CANNED_EXTRACTION)), **overrides}
