"""Check that the values the other checks rely on really appear in the original document.

The model has been caught replacing a misread GSTIN with one from its prompt (disp_01), masking an account number
(dev_013) and recalculating a line amount (disp_05). A check on such a value proves
nothing about the document, so the document goes to review.

This shows that a value is printed somewhere in the document, not that it is printed in the right role.
"""
from __future__ import annotations

import re
from decimal import Decimal

from .masking import accounts_shown
from .models import Invoice
from .parsing import UNITS
from .suspicious import readable_texts

IFSC_PATTERN = re.compile(r"\b[A-Z]{4}0[0-9]{6}\b")
NUMBER_PATTERN = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(lakh|crore))?", re.IGNORECASE)


def _printed(value: str, separators: str, texts: list[str]) -> bool:
    """Is `value` in the text as a whole word, allowing `separators` between its characters?"""
    characters = [re.escape(ch) for ch in re.sub(separators, "", value)]
    if not characters:
        return False
    pattern = rf"(?<![A-Z0-9])(?:{f'(?:{separators})*'.join(characters)})(?![A-Z0-9])"
    return any(re.search(pattern, text) for text in texts)


def _amounts(texts: list[str]) -> set[Decimal]:
    found = set()
    for text in texts:
        for number, unit in NUMBER_PATTERN.findall(text):
            value = Decimal(number.replace(",", ""))
            found.add(value)
            if unit:
                found.add(value * UNITS[unit.lower()])
    return found


def fields_not_in_document(inv: Invoice, raw_text: str) -> list[str]:
    """Names of the fields whose value isn't printed, or is printed but was left out (bank details)."""
    texts = [text.upper() for text in readable_texts(raw_text)]
    missing = []
    for field, separators in (("supplier_gstin", r"\s"), ("invoice_number", r"[\s/\-#.]"), ("ifsc", r"\s")):
        value = str(getattr(inv, field) or "").upper()
        if value and not _printed(value, separators, texts):
            missing.append(field)

    account = re.sub(r"[^0-9]", "", str(inv.bank_account or ""))
    whole = re.sub(r"[^0-9A-Z]", "", str(inv.bank_account or "").upper())  # an IBAN has letters between its digits
    if account and not any(_printed(value, r"[\s\-./,_]", texts) for value in (account, whole)):
        missing.append("bank_account")
    printed_ifscs = {code for text in texts for code in IFSC_PATTERN.findall(text)}
    if printed_ifscs - {"".join(str(inv.ifsc or "").split()).upper()}:
        missing.append("ifsc")
    if (printed_ifscs or accounts_shown(raw_text)) and not account:
        missing.append("bank_account")

    amounts = _amounts(texts)
    wanted = [("total", inv.total), ("cgst", inv.cgst), ("sgst", inv.sgst), ("igst", inv.igst)]
    wanted += [("line_items", item.amount) for item in inv.line_items]
    missing += [field for field, amount in wanted if amount and abs(amount) not in amounts]
    return list(dict.fromkeys(missing))
