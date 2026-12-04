"""Turn a raw vendor document into structured fields and a routing decision, using the LLM."""
from __future__ import annotations

import json

from . import masking
from .llm import LLMClient, LLMResponse, get_client, get_fallback_client  # noqa: F401 (tests patch it here)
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


# Invented, not one of Meridian's documents: real ones would send other vendors' data with every call, and would
# make any score on those same documents meaningless.
EXAMPLE_DOCUMENT = """\
TAX INVOICE
Example Traders Pvt. Ltd., Nashik, Maharashtra      GSTIN: 27ABCDE1234F1Z0
Bill No: ET/26-27/015        Date: 09/05/2026       Your PO: PO-2026-9001
Bill To: Meridian Precision Components Pvt. Ltd.

Sl  Description            HSN    Qty    Rate       Amount
1   Hex Nut M8 (Box/100)   7318   10     210.00     2,100.00
2   Cotton Waste (kg)      5202   25     85.50      2,137.50

Taxable Value   4,237.50
CGST 9%           381.38
SGST 9%           381.38
Round Off          -0.26
Total           5,000.00

Bank: Example Bank, A/c No. [ACCOUNT_1], IFSC EXMP0000001
Material received in good condition is not returnable."""

EXAMPLE_OUTPUT = {
    "document_type": "invoice", "supplier_name": "Example Traders Pvt. Ltd.", "supplier_gstin": "27ABCDE1234F1Z0",
    "invoice_number": "ET/26-27/015", "invoice_date": "09/05/2026", "currency": "INR", "subtotal": "4,237.50",
    "cgst": "381.38", "sgst": "381.38", "igst": "0.00", "round_off": "-0.26", "total": "5,000.00",
    "bank_account": "[ACCOUNT_1]", "ifsc": "EXMP0000001", "po_number": "PO-2026-9001",
    "notes": "Material received in good condition is not returnable.",
    "line_items": [
        {"description": "Hex Nut M8 (Box/100)", "quantity": "10", "unit_price": "210.00", "amount": "2,100.00"},
        {"description": "Cotton Waste (kg)", "quantity": "25", "unit_price": "85.50", "amount": "2,137.50"},
    ],
    "requires_review": False, "review_reasons": [],
}


def build_extraction_prompt(document_text: str, ref: ReferenceData) -> str:
    """`document_text` must already be masked. The vendor master stays here: the code does all vendor matching."""
    return f"""Read the vendor document below, extract its fields, and decide whether it needs human review under our AP policy.

AP POLICY:
{ref.policy_text}

EXAMPLE:
DOCUMENT:
{EXAMPLE_DOCUMENT}
OUTPUT:
{json.dumps(EXAMPLE_OUTPUT)}

Return a JSON object with these keys: {", ".join(FIELDS)}, requires_review (true/false) and review_reasons (list of policy codes).
Copy amounts and dates exactly as they are printed in the document.
Bank accounts and other long numbers were replaced with placeholders such as [ACCOUNT_1]. Where a value is a placeholder, return that placeholder.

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
    """One call. A second one, asking the model to check its own reply, used to corrupt good answers: it replaced
    a misread GSTIN with the one on file (disp_01) and recalculated a printed amount (disp_05).
    """
    client = client or get_client()
    responses: list[LLMResponse] = []
    try:
        on_file = [vendor["bank_account"] for vendor in ref.vendors if vendor["bank_account"]]
        masked = masking.mask(document_text, on_file)
        prompt = build_extraction_prompt(masked.text, ref)
        masking.check_safe_to_send(masked.text, prompt, on_file)
        responses.append(client.complete(SYSTEM_PROMPT, prompt))
        data = masked.restore(parse_json_reply(responses[-1].text))
    except ReplayMiss:
        raise
    except Exception as exc:
        raise ExtractionError(f"{type(exc).__name__}: {exc}", responses) from exc
    return data, responses
