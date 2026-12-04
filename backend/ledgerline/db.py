"""SQLite persistence."""
from __future__ import annotations

import json
import logging
import sqlite3
from decimal import Decimal

from .config import USD_TO_INR
from .llm.pricing import cost_usd
from .parsing import to_paise

logger = logging.getLogger(__name__)

MONEY_COLUMNS = ("subtotal", "cgst", "sgst", "igst", "round_off", "total")

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    filename TEXT,
    raw_text TEXT NOT NULL,
    document_type TEXT,
    supplier_name TEXT,
    supplier_gstin TEXT,
    invoice_number TEXT,
    invoice_date TEXT,
    currency TEXT,
    subtotal TEXT,
    cgst TEXT,
    sgst TEXT,
    igst TEXT,
    round_off TEXT,
    total TEXT,
    bank_account TEXT,
    ifsc TEXT,
    po_number TEXT,
    notes TEXT,
    line_items_json TEXT,
    warnings_json TEXT,
    needs_review INTEGER NOT NULL DEFAULT 0,
    review_reasons_json TEXT,
    review_details_json TEXT,
    required_approvals INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'ready_for_approval',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    user_id TEXT NOT NULL,
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    amount TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id TEXT NOT NULL,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    document_id TEXT NOT NULL,
    action TEXT NOT NULL,
    user_id TEXT NOT NULL,
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER REFERENCES invoices(id),
    document_id TEXT,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd REAL,
    latency_ms INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


UNIQUE_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS one_payment_per_invoice ON payments (invoice_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS one_approval_per_person ON approvals (invoice_id, user_id)",
)


def _correct_old_costs(conn: sqlite3.Connection) -> None:
    """Once per database: costs stored before the price table was fixed are 1,000 times too low, or 0 for a model
    that wasn't listed. The tokens were right, so work them out again. Later price changes leave old rows alone.
    """
    if conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    for row in conn.execute("SELECT id, model, input_tokens, output_tokens FROM llm_calls").fetchall():
        conn.execute("UPDATE llm_calls SET cost_usd = ? WHERE id = ?",
                     (cost_usd(row["model"], row["input_tokens"] or 0, row["output_tokens"] or 0), row["id"]))
    conn.execute("PRAGMA user_version = 1")
    conn.commit()


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    """CREATE TABLE IF NOT EXISTS leaves an older table as it was: add the columns it lacks."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(invoices)")}
    if "review_details_json" not in columns:  # the flagged rules' explanations (flags.py)
        conn.execute("ALTER TABLE invoices ADD COLUMN review_details_json TEXT")
        conn.commit()


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _add_missing_columns(conn)
    _correct_old_costs(conn)
    for index in UNIQUE_INDEXES:
        try:
            conn.execute(index)
        except sqlite3.IntegrityError as exc:
            # The starter could pay twice. Those rows need a person, and must not stop the system from opening:
            # approvals.py still prevents new ones.
            logger.warning("[double entries in %s] clean them up so this can be enforced: %s", path, exc)
    return conn


def amount_text(amount: Decimal | None) -> str | None:
    """SQLite has no decimal type, so amounts are stored as text. None stays NULL."""
    return None if amount is None else str(amount)


def decimal_or_none(value) -> Decimal | None:
    """The reverse of amount_text. Databases made before that hold REAL, which str() also reads correctly."""
    return None if value is None else Decimal(str(value))


def get_invoice(conn: sqlite3.Connection, invoice_id: int, org_id: str | None = None) -> dict | None:
    """One invoice. With `org_id`, only if it belongs to that organisation."""
    row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if row is None or (org_id is not None and row["org_id"] != org_id):
        return None
    inv = dict(row)
    for col in ("line_items_json", "warnings_json", "review_reasons_json"):
        inv[col.removesuffix("_json")] = json.loads(inv.pop(col) or "[]")
    inv["review_details"] = json.loads(inv.pop("review_details_json") or "{}")  # reason code -> explanation
    for col in MONEY_COLUMNS:
        inv[col] = to_paise(decimal_or_none(inv[col]))
    for item in inv["line_items"]:
        for key in ("quantity", "unit_price", "amount"):
            item[key] = decimal_or_none(item[key])
    inv["needs_review"] = bool(inv["needs_review"])
    usage = conn.execute(
        "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS input_tokens, "
        "COALESCE(SUM(output_tokens), 0) AS output_tokens, COALESCE(SUM(cost_usd), 0) AS cost_usd, "
        "COUNT(*) - COUNT(cost_usd) AS unpriced, "
        "COALESCE(SUM(latency_ms), 0) AS latency_ms FROM llm_calls WHERE invoice_id = ?",
        (invoice_id,),
    ).fetchone()
    inv["usage"] = {
        "llm_calls": usage["calls"],
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        # None, not 0, if any call used a model whose price we don't know.
        "cost_inr": None if usage["unpriced"] else round(usage["cost_usd"] * USD_TO_INR, 4),
        "latency_ms": usage["latency_ms"],
    }
    return inv
