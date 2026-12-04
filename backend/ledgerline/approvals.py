"""Approve and reject decisions, following AP_POLICY.md §4.

Each decision runs in one write transaction (BEGIN IMMEDIATE), so simultaneous requests are handled one after
the other, and unique indexes back that up. Repeating your own decision changes nothing and returns the same
result, so a double click or a retry is safe.

Not enforced here: who the user is. `user_id` comes from the request, and the API has no login.
"""
from __future__ import annotations

import sqlite3

from . import db


class DecisionRefused(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _why_not_payable(invoice: dict) -> str | None:
    if invoice["document_type"] == "credit_note":
        return "Credit notes are never approved for payment."
    if "duplicate" in invoice["review_reasons"]:
        return "This invoice is flagged as a duplicate. It can only be rejected."
    if invoice["total"] is None or invoice["total"] <= 0:
        return "This document has no total to pay. Reject it and process it again."
    return None


def _approvers(conn: sqlite3.Connection, invoice_id: int) -> set[str]:
    rows = conn.execute("SELECT user_id FROM approvals WHERE invoice_id = ?", (invoice_id,))
    return {row["user_id"].strip().lower() for row in rows}


def _log(conn: sqlite3.Connection, invoice: dict, action: str, user_id: str, note: str) -> None:
    conn.execute("INSERT INTO audit_log (org_id, invoice_id, document_id, action, user_id, note) VALUES (?, ?, ?, ?, ?, ?)",
                 (invoice["org_id"], invoice["id"], invoice["document_id"], action, user_id, note))


def _approve(conn: sqlite3.Connection, invoice: dict, user_id: str, note: str) -> dict:
    approvers = _approvers(conn, invoice["id"])
    if user_id not in approvers:
        if invoice["status"] in ("approved", "rejected"):
            raise DecisionRefused(409, f"This document is already {invoice['status']}.")
        problem = _why_not_payable(invoice)
        if problem:
            raise DecisionRefused(409, problem)
        if invoice["needs_review"] and not note:
            raise DecisionRefused(400, "Add a note: this document needed review.")
        conn.execute("INSERT INTO approvals (invoice_id, user_id, note) VALUES (?, ?, ?)", (invoice["id"], user_id, note))
        _log(conn, invoice, "approve", user_id, note)
        approvers.add(user_id)
        if len(approvers) >= invoice["required_approvals"]:
            conn.execute("UPDATE invoices SET status = 'approved' WHERE id = ?", (invoice["id"],))
            conn.execute("INSERT INTO payments (invoice_id, amount) VALUES (?, ?)",
                         (invoice["id"], db.amount_text(invoice["total"])))
            invoice["status"] = "approved"
    return {"id": invoice["id"], "approvals": len(approvers), "required_approvals": invoice["required_approvals"],
            "status": invoice["status"]}


def _reject(conn: sqlite3.Connection, invoice: dict, user_id: str, note: str) -> dict:
    if invoice["status"] == "approved":
        raise DecisionRefused(409, "This document is already approved and its payment instruction exists.")
    if invoice["status"] != "rejected":
        conn.execute("UPDATE invoices SET status = 'rejected' WHERE id = ?", (invoice["id"],))
        _log(conn, invoice, "reject", user_id, note)
    return {"id": invoice["id"], "status": "rejected"}


def decide(conn: sqlite3.Connection, action: str, invoice_id: int, org_id: str, user_id: str, note: str) -> dict:
    """Apply "approve" or "reject", or raise DecisionRefused and change nothing."""
    user_id, note = user_id.strip().lower(), note.strip()
    if not user_id:
        raise DecisionRefused(400, "A user is required.")
    conn.execute("BEGIN IMMEDIATE")
    try:
        invoice = db.get_invoice(conn, invoice_id, org_id)
        if invoice is None:
            raise DecisionRefused(404, "Invoice not found")
        result = (_approve if action == "approve" else _reject)(conn, invoice, user_id, note)
        conn.commit()
        return result
    except BaseException:
        conn.rollback()
        raise
