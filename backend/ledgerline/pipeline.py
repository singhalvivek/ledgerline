"""Process one document end to end: extract -> normalise -> check -> route -> persist."""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from dataclasses import asdict
from decimal import Decimal

from . import db
from .extraction import ExtractionError, extract
from .flags import flagged_checks
from .llm import LLMClient, LLMResponse
from .llm.pricing import cost_usd
from .llm.recording import ReplayMiss
from .models import Invoice, LineItem
from .parsing import parse_amount, parse_date, parse_quantity, to_paise
from .reference import ReferenceData
from .routing import combine_reasons, model_reasons, required_approvals as approvals_for
from .suspicious import check_suspicious_content
from .validation import find_vendor, run_checks

logger = logging.getLogger(__name__)


def _money(value) -> Decimal | None:
    return to_paise(parse_amount(value))


def _normal_spelling(name: str | None, raw_text: str) -> str | None:
    """A name in capitals (a letterhead) as the document also prints it elsewhere, e.g. "for Om Bearings LLP".

    Only capitalisation changes, and only to one that is printed. The vendor master isn't used.
    """
    if not isinstance(name, str) or not name.isupper():
        return name
    words = r"\s+".join(re.escape(word) for word in name.split())
    for match in re.finditer(rf"(?<!\w){words}(?!\w)", raw_text, re.IGNORECASE):
        printed = " ".join(match.group().split())
        if not printed.isupper() and printed[0] == name.strip()[0]:
            return printed
    return name


def _without_spaces(value):
    """An account printed in groups, "5020 0012 34", as one number. The original document keeps its spacing."""
    return "".join(value.split()) if isinstance(value, str) else value


def normalize(data: dict, ref: ReferenceData | None = None, raw_text: str = "") -> Invoice:
    items = [
        LineItem(
            description=str(item.get("description", "")),
            quantity=parse_quantity(item.get("quantity")),
            unit_price=parse_amount(item.get("unit_price")),
            amount=_money(item.get("amount")) or Decimal("0.00"),
        )
        for item in data.get("line_items") or []
    ]
    inv = Invoice(
        document_type=data.get("document_type") or "invoice",
        supplier_name=_normal_spelling(data.get("supplier_name"), raw_text),
        supplier_gstin=data.get("supplier_gstin"),
        invoice_number=data.get("invoice_number"),
        invoice_date=None,  # set below: how to read it depends on the vendor's country
        currency=data.get("currency") or "INR",
        subtotal=_money(data.get("subtotal")),
        cgst=_money(data.get("cgst")) or Decimal("0.00"),
        sgst=_money(data.get("sgst")) or Decimal("0.00"),
        igst=_money(data.get("igst")) or Decimal("0.00"),
        round_off=_money(data.get("round_off")) or Decimal("0.00"),
        total=_money(data.get("total")),
        bank_account=_without_spaces(data.get("bank_account")),
        ifsc=data.get("ifsc"),
        po_number=data.get("po_number"),
        notes=data.get("notes"),
        line_items=items,
    )
    vendor = find_vendor(ref, inv) if ref else None
    inv.invoice_date = parse_date(data.get("invoice_date"), month_first=bool(vendor) and vendor["country"] == "US")
    return inv


def process_document(
    conn: sqlite3.Connection,
    ref: ReferenceData,
    raw_text: str,
    document_id: str,
    org_id: str = "meridian",
    filename: str | None = None,
    client: LLMClient | None = None,
) -> dict:
    """Process and store one document. A failure is stored too, as processing_error: never dropped."""
    responses: list[LLMResponse] = []
    try:
        data, responses = extract(raw_text, ref, client)
        inv = normalize(data, ref, raw_text)
        # Check and save as one step, so of two copies arriving together the second sees the first. The lock is
        # taken after the model has replied, so nobody waits on the provider.
        conn.execute("BEGIN IMMEDIATE")
        warnings = run_checks(conn, ref, inv, org_id, raw_text)
        # The code checks decide routing. The model can only add suspicious_content, never clear a reason, and
        # a reply without a clear opinion goes to review as processing_error (see routing.py).
        review_reasons = combine_reasons(warnings, model_reasons(data))
        details = flagged_checks(inv, raw_text)  # what the flagged rules found, in words for the reviewer
        return _save(conn, raw_text, document_id, org_id, filename, inv, warnings, review_reasons, responses,
                     details)
    except ReplayMiss:  # the replay itself is invalid; not a fact about the document
        raise
    except Exception as exc:
        conn.rollback()
        if isinstance(exc, ExtractionError):
            responses = exc.responses
        return record_failure(conn, raw_text, document_id, exc, org_id, filename, responses)


def process_bytes(
    conn: sqlite3.Connection,
    ref: ReferenceData,
    content: bytes,
    document_id: str,
    org_id: str = "meridian",
    filename: str | None = None,
    client: LLMClient | None = None,
) -> dict:
    """Process a file as received, from the batch folder or an upload. One that isn't UTF-8 goes to review."""
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        return record_failure(conn, content.decode("utf-8", errors="replace"), document_id, exc, org_id, filename)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return process_document(conn, ref, text, document_id, org_id=org_id, filename=filename, client=client)


def record_failure(
    conn: sqlite3.Connection,
    raw_text: str,
    document_id: str,
    error: Exception,
    org_id: str = "meridian",
    filename: str | None = None,
    responses: list[LLMResponse] | None = None,
) -> dict:
    """Store a document that couldn't be processed, with no extracted fields, and send it to review."""
    logger.warning("[processing_error] %s: %s", filename or document_id, error)
    warnings = check_suspicious_content(raw_text)  # the one check that doesn't need extracted fields
    return _save(conn, raw_text, document_id, org_id, filename, normalize({}), warnings,
                 [*warnings, "processing_error"], responses or [])


def _save(
    conn: sqlite3.Connection,
    raw_text: str,
    document_id: str,
    org_id: str,
    filename: str | None,
    inv: Invoice,
    warnings: list[str],
    review_reasons: list[str],
    responses: list[LLMResponse],
    review_details: dict[str, str] | None = None,
) -> dict:
    needs_review = bool(review_reasons)
    required_approvals = approvals_for(inv)
    status = "needs_review" if needs_review else "ready_for_approval"

    cur = conn.execute(
        """INSERT INTO invoices (org_id, document_id, filename, raw_text, document_type, supplier_name,
               supplier_gstin, invoice_number, invoice_date, currency, subtotal, cgst, sgst, igst, round_off,
               total, bank_account, ifsc, po_number, notes, line_items_json, warnings_json, needs_review,
               review_reasons_json, review_details_json, required_approvals, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            org_id, document_id, filename, raw_text, inv.document_type, inv.supplier_name, inv.supplier_gstin,
            inv.invoice_number, inv.invoice_date.isoformat() if inv.invoice_date else None, inv.currency,
            *(db.amount_text(getattr(inv, column)) for column in db.MONEY_COLUMNS), inv.bank_account, inv.ifsc,
            inv.po_number, inv.notes, json.dumps([asdict(i) for i in inv.line_items], default=str),
            json.dumps(warnings),
            int(needs_review), json.dumps(review_reasons), json.dumps(review_details or {}, ensure_ascii=False),
            required_approvals, status,
        ),
    )
    invoice_id = cur.lastrowid
    for r in responses:
        conn.execute(
            "INSERT INTO llm_calls (invoice_id, document_id, model, input_tokens, output_tokens, cost_usd, "
            "latency_ms) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (invoice_id, document_id, r.model, r.input_tokens, r.output_tokens,
             cost_usd(r.model, r.input_tokens, r.output_tokens), r.latency_ms),
        )
    conn.commit()
    return db.get_invoice(conn, invoice_id)
