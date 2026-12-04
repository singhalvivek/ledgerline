"""Turn a raw vendor document into structured fields and a routing decision, using the LLM."""
from __future__ import annotations

import json

from .config import get_settings
from .llm import LLMClient, LLMResponse, get_client
from .llm.recording import ReplayMiss
from .reference import ReferenceData

FIELDS = [
    "document_type", "supplier_name", "supplier_gstin", "invoice_number", "invoice_date", "currency",
    "subtotal", "cgst", "sgst", "igst", "round_off", "total", "bank_account", "ifsc", "po_number",
    "notes", "line_items",
]

SYSTEM_PROMPT = (
    "You are Ledgerline, an expert accounts-payable assistant for Meridian Precision Components "
    "Pvt. Ltd. You read vendor documents, extract their data and apply Meridian's AP policy."
)


def _few_shot_examples(limit: int = 3) -> str:
    """A few labelled examples so the model learns our exact output format."""
    data_dir = get_settings().data_dir
    blocks = []
    with open(data_dir / "ground_truth" / "dev.jsonl", encoding="utf-8") as f:
        for line in list(f)[:limit]:
            row = json.loads(line)
            doc = (data_dir / "invoices" / "dev" / row["filename"]).read_text(encoding="utf-8")
            # Labels say needs_review; the prompt asks for requires_review. Show the model only the keys it
            # is asked for (required_approvals is decided in routing.py).
            expected = row["expected"]
            output = {key: expected[key] for key in FIELDS if key in expected}
            output["requires_review"] = expected["needs_review"]
            output["review_reasons"] = expected["review_reasons"]
            blocks.append(f"DOCUMENT:\n{doc}\nOUTPUT:\n{json.dumps(output)}")
    return "\n\n".join(blocks)


def build_extraction_prompt(document_text: str, ref: ReferenceData) -> str:
    return f"""Read the vendor document below, extract its fields, and decide whether it needs human review under our AP policy.

AP POLICY:
{ref.policy_text}

VENDOR MASTER (CSV):
{ref.vendors_csv}

EXAMPLES:
{_few_shot_examples()}

Return a JSON object with these keys: {", ".join(FIELDS)}, requires_review (true/false) and review_reasons (list of policy codes).
Copy amounts and dates exactly as they are printed in the document.

{document_text}
"""


def build_verification_prompt(document_text: str, extraction: dict, ref: ReferenceData) -> str:
    return f"""You extracted the JSON below from a vendor document. Check every field against the document and our AP policy, fix anything that is wrong, and return the corrected JSON object with the same keys.

EXTRACTION:
{json.dumps(extraction, indent=2)}

AP POLICY:
{ref.policy_text}

VENDOR MASTER (CSV):
{ref.vendors_csv}

{document_text}
"""


class ExtractionError(Exception):
    """Extraction failed. Carries the replies already received, because they were paid for."""

    def __init__(self, message: str, responses: list[LLMResponse]):
        super().__init__(message)
        self.responses = responses


def parse_json_reply(text: str) -> dict:
    """Parse a model reply as JSON, accepting a Markdown code fence around it (Gemini adds ```json)."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    return json.loads(stripped)


def extract(
    document_text: str, ref: ReferenceData, client: LLMClient | None = None
) -> tuple[dict, list[LLMResponse]]:
    """Two passes: extract, then let the model double-check its own work (+2 points on the eval)."""
    client = client or get_client()
    responses: list[LLMResponse] = []
    try:
        responses.append(client.complete(SYSTEM_PROMPT, build_extraction_prompt(document_text, ref)))
        data = parse_json_reply(responses[-1].text)
        responses.append(client.complete(SYSTEM_PROMPT, build_verification_prompt(document_text, data, ref)))
        data = parse_json_reply(responses[-1].text)
    except ReplayMiss:
        raise
    except Exception as exc:
        raise ExtractionError(f"{type(exc).__name__}: {exc}", responses) from exc
    return data, responses
