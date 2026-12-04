"""Routing: decide needs_review, review reasons and required approvals in code.

The deterministic checks in validation.py are authoritative. The model can't clear a reason, and can add
only `suspicious_content`, which takes judgement; the code decides every other rule itself. A reply that
doesn't give a clear opinion is treated as unreliable and goes to review as `processing_error`
(AP_POLICY.md §3).
"""
from __future__ import annotations

from decimal import Decimal

from .models import Invoice

# AP_POLICY.md §3. New codes are allowed only behind a flag.
REVIEW_REASONS = frozenset({
    "credit_note", "duplicate", "gstin_invalid", "vendor_unknown", "vendor_new", "bank_details_changed",
    "tax_type_mismatch", "totals_mismatch", "foreign_currency", "suspicious_content", "processing_error",
})

# What the model may add. processing_error is here because a model saying it couldn't read the document
# is a reason not to trust its reply.
MODEL_REASONS = frozenset({"suspicious_content", "processing_error"})

HIGH_VALUE_THRESHOLD = Decimal("500000.00")  # AP_POLICY.md §4.1: ₹5,00,000.00 *or more* needs two approvals


def model_reasons(data: dict) -> list[str]:
    """The review reasons the model's reply adds, or `processing_error` when the reply can't be trusted.

    Unreliable means any of: `requires_review` missing or not a JSON boolean, `review_reasons` missing or
    not a list, a reason code that isn't in the policy, or `requires_review: true` with no valid reason.
    `requires_review: false` never removes a reason. Policy codes the code decides itself are ignored.
    """
    requires_review = data.get("requires_review")
    listed = data.get("review_reasons")
    reliable = isinstance(requires_review, bool) and isinstance(listed, list)

    reasons: list[str] = []
    valid = 0
    for code in listed if isinstance(listed, list) else []:
        if isinstance(code, str) and code in REVIEW_REASONS:
            valid += 1
            if code in MODEL_REASONS and code not in reasons:
                reasons.append(code)
        else:
            reliable = False
    if requires_review is True and not valid:
        reliable = False

    if not reliable and "processing_error" not in reasons:
        reasons.append("processing_error")
    return reasons


def combine_reasons(check_reasons: list[str], extra: list[str]) -> list[str]:
    """Union of reason lists, in first-seen order, without duplicates."""
    out: list[str] = []
    for code in [*check_reasons, *extra]:
        if code not in out:
            out.append(code)
    return out


def required_approvals(inv: Invoice) -> int:
    """AP_POLICY.md §4.1. An unknown total may be ₹5,00,000 or more, so it counts as high value."""
    if inv.document_type == "credit_note":
        return 0
    if (inv.currency or "").strip().upper() != "INR":
        return 2
    if inv.total is None or inv.total >= HIGH_VALUE_THRESHOLD:
        return 2
    return 1
