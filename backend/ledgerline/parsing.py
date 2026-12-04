"""Turn the strings the model copies off the page into Python values."""
from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from dateutil import parser as dateparser

PAISE = Decimal("0.01")
UNITS = {"lakh": Decimal(100_000), "crore": Decimal(10_000_000)}
AMOUNT_PATTERN = re.compile(
    r"(?P<sign1>-?)\s*(?:rs\.?|inr|rupees|us\$|usd|eur|gbp|[₹$€£])?\s*(?P<sign2>-?)\s*"
    r"(?P<number>\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
    r"\s*(?:(?P<unit>lakh|crore)s?)?\s*(?:inr|rupees|usd|eur|gbp)?\s*(?:/-)?\s*(?:only)?"
)


def parse_amount(value) -> Decimal | None:
    """'₹ 1,23,456.00' -> Decimal('123456.00'). Also Rs., INR, /-, lakh and crore (policy §1).

    Raises ValueError for anything ambiguous, so the document goes to review instead of being guessed.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"not an amount: {value!r}")
    text = str(value).strip().lower().replace("−", "-")
    negative = False
    if text.startswith("(-)"):
        text, negative = text[3:].strip(), True
    elif text.startswith("(") and text.endswith(")"):
        text, negative = text[1:-1].strip(), True
    match = AMOUNT_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"not an amount: {value!r}")
    amount = Decimal(match["number"].replace(",", "")) * UNITS.get(match["unit"], Decimal(1))
    return -amount if negative or match["sign1"] or match["sign2"] else amount


def to_paise(amount: Decimal | None) -> Decimal | None:
    """Policy §1: amounts are exact decimals with two places. Adding 0 turns -0.00 into 0.00."""
    return None if amount is None else amount.quantize(PAISE, ROUND_HALF_UP) + 0


def parse_date(value, month_first: bool = False) -> date | None:
    """Read a printed date. Day first, except for US vendors (policy §1); year-first dates are never swapped."""
    if not value:
        return None
    text = str(value).strip()
    year_first = text[:4].isdigit()
    return dateparser.parse(text, dayfirst=not (month_first or year_first), yearfirst=year_first).date()
