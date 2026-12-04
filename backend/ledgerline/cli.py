"""Batch processing.  This is the interface Meridian's nightly batch job uses:

    python -m ledgerline.cli predict --input ../data/invoices/dev --reference ../data/reference \
        --output ../submission/predictions_dev.jsonl

See docs/OUTPUT_CONTRACT.md for the output format.
"""
from __future__ import annotations

import argparse
import json
import tempfile
from decimal import Decimal
from pathlib import Path

from . import db, extraction
from .llm.recording import RecordingClient, ReplayClient
from .pipeline import process_bytes
from .reference import load_reference

SUPPORTED_SUFFIXES = {".txt", ".eml", ".json"}
MONEY_FIELDS = ["subtotal", "cgst", "sgst", "igst", "round_off", "total"]
TEXT_FIELDS = ["document_type", "supplier_name", "supplier_gstin", "invoice_number", "invoice_date", "currency",
               "bank_account", "ifsc", "po_number"]


def _plain(value: Decimal | None, places: int = 0) -> str | None:
    """12.0 -> "12" and 1450 -> "1450.00" with places=2. Extra printed digits are kept."""
    if value is None:
        return None
    text = format(value.normalize(), "f")
    return f"{value:.{places}f}" if len(text.partition(".")[2]) < places else text


def _line_item(item: dict) -> dict:
    return {"description": item["description"], "quantity": _plain(item["quantity"]),
            "unit_price": _plain(item["unit_price"], 2), "amount": _plain(item["amount"], 2)}


def to_contract(invoice: dict) -> dict:
    out = {"document_id": invoice["document_id"]}
    out.update({f: invoice[f] for f in TEXT_FIELDS})
    out.update({f: None if invoice[f] is None else f"{invoice[f]:.2f}" for f in MONEY_FIELDS})
    out["line_items"] = [_line_item(item) for item in invoice["line_items"]]
    out["needs_review"] = invoice["needs_review"]
    out["review_reasons"] = invoice["review_reasons"]
    out["review_details"] = invoice["review_details"]  # extra field: flagged rules' explanations (flags.py)
    out["required_approvals"] = invoice["required_approvals"]
    out["usage"] = invoice["usage"]
    return out


def predict(args: argparse.Namespace) -> None:
    ref = load_reference(args.reference)
    db_path = args.db or str(Path(tempfile.mkdtemp(prefix="ledgerline-")) / "predict.db")
    conn = db.connect(db_path)
    documents = sorted(p for p in Path(args.input).iterdir() if p.suffix in SUPPORTED_SUFFIXES)
    # Raw replies are saved next to the predictions, so a change can be tried offline with --replay. The fallback
    # model's go in their own file, because both models answer the same prompt. A replay uses a fallback only if
    # the recorded run had one.
    if args.replay:
        client = ReplayClient(args.replay)
        fallback_replies = Path(f"{args.replay}.fallback")
        fallback = ReplayClient(fallback_replies) if fallback_replies.exists() else None
    else:
        client = RecordingClient(extraction.get_client(), f"{args.output}.replies")
        fallback = extraction.get_fallback_client()
        fallback = fallback and RecordingClient(fallback, f"{args.output}.replies.fallback")
    failed = 0
    with open(args.output, "w", encoding="utf-8") as out:
        for path in documents:
            client.document_id = path.stem
            if fallback:
                fallback.document_id = path.stem
            invoice = process_bytes(conn, ref, path.read_bytes(), path.stem, filename=path.name, client=client,
                                    fallback=fallback)
            failed += "processing_error" in invoice["review_reasons"]
            out.write(json.dumps(to_contract(invoice), ensure_ascii=False) + "\n")
    print(f"wrote {len(documents)} predictions to {args.output} ({failed} with processing_error)")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ledgerline")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("predict", help="process a folder of documents and write predictions.jsonl")
    p.add_argument("--input", required=True, help="folder containing .txt / .eml / .json documents")
    p.add_argument("--reference", default=None, help="folder with vendors.csv, paid_invoices.csv, buyer.json")
    p.add_argument("--output", required=True, help="where to write predictions (JSON Lines)")
    p.add_argument("--db", default=None, help="SQLite file to use (default: a fresh temporary database)")
    p.add_argument("--replay", default=None, metavar="REPLIES",
                   help="answer from a saved <output>.replies file instead of calling the provider")
    args = parser.parse_args(argv)
    if args.command == "predict":
        predict(args)


if __name__ == "__main__":
    main()
