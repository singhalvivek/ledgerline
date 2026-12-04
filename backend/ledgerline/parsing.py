"""Turn the strings the model copies off the page into Python values."""
from __future__ import annotations

from datetime import date

from dateutil import parser as dateparser


def parse_amount(value) -> float | None:
    """'₹ 1,23,456.00' -> 123456.0"""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace("₹", "").replace("INR", "").replace(",", "").strip()
    return float(cleaned)


def parse_date(value, month_first: bool = False) -> date | None:
    """Read a printed date. Day first, except for US vendors (policy §1); year-first dates are never swapped."""
    if not value:
        return None
    text = str(value).strip()
    year_first = text[:4].isdigit()
    return dateparser.parse(text, dayfirst=not (month_first or year_first), yearfirst=year_first).date()
