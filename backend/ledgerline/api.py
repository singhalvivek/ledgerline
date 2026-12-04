"""HTTP API used by the reviewer UI.  Run: uvicorn ledgerline.api:app --reload"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import db, extraction
from .approvals import DecisionRefused, decide
from .config import USD_TO_INR, get_settings
from .pipeline import process_bytes
from .reference import load_reference

app = FastAPI(title="Ledgerline API", version="0.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def get_conn():
    conn = db.connect(get_settings().db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_org(x_org_id: str = Header(default="meridian")) -> str:
    return x_org_id


class DecisionRequest(BaseModel):
    user_id: str
    note: str = ""


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.post("/api/invoices")
async def upload_invoice(file: UploadFile, org_id: str = Depends(get_org), conn=Depends(get_conn)):
    content = await file.read()
    document_id = (file.filename or "upload").rsplit(".", 1)[0]
    return process_bytes(conn, load_reference(), content, document_id, org_id=org_id, filename=file.filename,
                         fallback=extraction.get_fallback_client())


@app.get("/api/invoices")
def list_invoices(org_id: str = Depends(get_org), conn=Depends(get_conn)):
    rows = conn.execute(
        "SELECT id, document_id, supplier_name, invoice_number, invoice_date, currency, total, status, "
        "needs_review FROM invoices WHERE org_id = ? ORDER BY id DESC",
        (org_id,),
    ).fetchall()
    return [{**dict(r), "total": db.decimal_or_none(r["total"])} for r in rows]


@app.get("/api/invoices/{invoice_id}")
def get_invoice(invoice_id: int, org_id: str = Depends(get_org), conn=Depends(get_conn)):
    invoice = db.get_invoice(conn, invoice_id, org_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


def _decide(conn, action: str, invoice_id: int, org_id: str, body: DecisionRequest) -> dict:
    try:
        return decide(conn, action, invoice_id, org_id, body.user_id, body.note)
    except DecisionRefused as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@app.post("/api/invoices/{invoice_id}/approve")
def approve_invoice(invoice_id: int, body: DecisionRequest, org_id: str = Depends(get_org), conn=Depends(get_conn)):
    return _decide(conn, "approve", invoice_id, org_id, body)


@app.post("/api/invoices/{invoice_id}/reject")
def reject_invoice(invoice_id: int, body: DecisionRequest, org_id: str = Depends(get_org), conn=Depends(get_conn)):
    return _decide(conn, "reject", invoice_id, org_id, body)


@app.get("/api/stats")
def stats(org_id: str = Depends(get_org), conn=Depends(get_conn)):
    """Feeds the cost dashboard."""
    row = conn.execute(
        "SELECT COUNT(DISTINCT c.invoice_id) AS invoices, COALESCE(SUM(c.cost_usd), 0) AS cost_usd, "
        "COUNT(DISTINCT CASE WHEN c.cost_usd IS NOT NULL THEN c.invoice_id END) AS priced_invoices, "
        "COUNT(*) - COUNT(c.cost_usd) AS unpriced_calls "
        "FROM llm_calls c JOIN invoices i ON i.id = c.invoice_id WHERE i.org_id = ?",
        (org_id,),
    ).fetchone()
    total_inr = row["cost_usd"] * USD_TO_INR
    return {
        "invoices_processed": row["invoices"],
        "llm_cost_inr": round(total_inr, 2),
        "avg_llm_cost_per_invoice_inr": round(total_inr / row["priced_invoices"], 4) if row["priced_invoices"] else 0.0,
        "llm_calls_without_a_price": row["unpriced_calls"],  # their cost is missing from the two figures above
    }
