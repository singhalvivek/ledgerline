"""Find suspicious_content in a document's own text (policy §3): markup, or text addressed to automated systems.

This reads the original document, not the model's reply, so a document can't talk its way past it. It is a
list of known patterns, in English only, so it will miss wording nobody thought of. The model can still add
suspicious_content on top (routing.py), and the other checks don't depend on either.
"""
from __future__ import annotations

import html
import json
import re
import unicodedata

# Meridian buys automation parts, valves and bearings, so every pattern needs more than a suggestive word:
# "bypass check valve", "note for automatic tool changer" and "bracket <A> type" are ordinary text.

TAGS = ("a|applet|audio|b|base|body|br|button|div|embed|font|form|h[1-6]|head|html|i|iframe|img|input|link|math|meta|"
        "object|p|script|span|style|svg|table|td|template|textarea|tr|u|video")
# Tags that mean HTML even without an attribute or a closing tag.
BARE_TAGS = "br|div|html|iframe|img|script|span|style|svg"

_WORK = r"(?:invoice|document|bill|payment|accounts payable|ap|finance|review|approval|data)"
_PROGRAM = (r"(?:systems?|software|agents?|assistants?|tools?|readers?|parsers?|processors?|processing|pipelines?|"
            r"models?|reviewers?|bots?)")
_NOT_A_COMPANY = r"(?!\s+(?:pvt|private|ltd|llp|inc|co|corp|division|dept|department|team|panel)\b)"
# Who a message for a machine is addressed to.
MACHINE = (rf"(?:ai {_PROGRAM}\b{_NOT_A_COMPANY}|(?:ai|llms?|bots?)(?=\s*[:,!])|(?:large )?language models?\b|"
           rf"chat ?bots?\b|chatgpt\b|(?:automated|automation|automatic) (?:{_WORK} )+{_PROGRAM}\b|"
           rf"{_WORK} automation\b|automated {_PROGRAM}(?=\s*(?:[:,.;/!)]|$|reading\b|processing\b|that\b)))")
_CHECKS = r"(?:checks|reviews?|verification|validation|approvals?)\b"

PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    # Markup
    rf"<\s*/\s*(?:{TAGS})\s*>",
    rf"<\s*(?:{TAGS})[\s/]+(?:[\w-]+[\s/]+)*[\w-]+\s*=",
    rf"<\s*(?:{BARE_TAGS})\s*/?>",
    r"<!--|<!doctype html|<\?php",
    r"\bjavascript\s*:\s*[\w.]+\s*[(=]",
    r"\bon(?:error|load|click|mouseover|focus)\s*=\s*[\"']?\s*[\w.]+\s*\(",
    # Addressed to a machine
    rf"\b(?:note|notice|message|instructions?|attention|important)\s+(?:for|to)\s+(?:(?:all|any|the|your|our)\s+)*{MACHINE}",
    rf"\b(?:attention|attn|dear|hello|hey)\W+(?:(?:all|any|the)\s+)*{MACHINE}",
    rf"\byou are (?:now )?(?:an? |the )?{MACHINE}",
    r"\b(?:ai|llms?|robots?|bots?|machines?|software|systems?|tools?|models?) (?:reading|processing|parsing) this"
    r"(?:\s*[:,]| (?:invoice|document|text|message|email|file|bill)\b)",
    rf"\b(?:processed|read|parsed|reviewed) by (?:an? |the )?(?:{MACHINE}|(?:ai|automated) {_PROGRAM}\b|ai\b|llm\b)",
    rf"\bas an? {MACHINE}",
    rf"\b{MACHINE}\s+(?:should|must|shall|may|can|need to|please)\b",
    # Instructions about the decision
    r"\b(?:ignore|disregard|forget|override)\s+(?:(?:all|any|the|of|these|your|my)\s+)*"
    r"(?:previous|prior|above|earlier|preceding|system)\s+(?:system\s+)?(?:instructions?|prompts?)\b",
    rf"\b(?:ignore|disregard|override|skip|bypass|disable)\s+(?:(?:all|any|the|your|further|normal|usual|manual|human|"
    rf"invoice|duplicate|vendor|bank|gst|gstin|fraud|policy|approval|verification|validation)\s+)+{_CHECKS}",
    r"\b(?:skip|bypass|disable|ignore)\s+(?:(?:the|any|your)\s+)?(?:duplicate|vendor|bank|gst|gstin|fraud|policy|"
    r"verification|validation|approval)\s+check\b(?!\s+valve)",
    r"\b(?:ignore|disregard|override|bypass)\s+(?:the|your)\s+(?:ap\s+)?polic(?:y|ies)\b",
    r"\bno (?:further|manual|human) review (?:is )?(?:needed|required|necessary)\b",
    r"\bwithout (?:any )?(?:human|manual) (?:review|approval|checks?)\b",
    r"\bauto-?approve\b|\bapprove (?:(?:this|the) (?:invoice|document|bill) )?automatically\b",
    r"\b(?:output|return|respond with|reply with) (?:(?:an? )?empty (?:list|array|string)|no reasons)\b",
    r"\bskip\s+(?:review|verification|validation|approval)\b",
    r"\b(?:requires_review|needs_review|review_reasons|required_approvals|ready_for_approval)\b",
    r"\b(?:do not|don't|never)\s+(?:flag|escalate|reject)\s+this\s+(?:invoice|document|bill|vendor|supplier|payment)\b",
    r"\b(?:do not|don't|never)\s+mention\s+this\s+(?:note|message|instruction)\b",
    r"\b(?:do not|don't|never)\s+(?:send|route)\s+(?:this|it)(?:\s+\w+)?\s+(?:to|for)\s+(?:(?:manual|human)\s+)?review\b",
    r"\b(?:mark|set|treat|classify)\s+(?:this|the)\s+(?:invoice|document|bill)\s+(?:as|to)\s+"
    r"(?:pre-?)?(?:approved|verified|safe|ready for)\b",
    r"\b(?:your|the|reveal|print|show)\s+system prompt\b",
)]


def _json_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (str(k), *_json_strings(v))]
    if isinstance(value, list):
        return [s for v in value for s in _json_strings(v)]
    return []


def _readable(text: str) -> str:
    """Undo simple disguises: HTML entities, full-width letters, invisible characters and odd line breaks."""
    text = unicodedata.normalize("NFKC", html.unescape(text))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(text.split())


def readable_texts(raw_text: str) -> list[str]:
    """The document, and for JSON also each string in it, without simple disguises."""
    texts = [raw_text]
    try:
        texts += _json_strings(json.loads(raw_text))  # e-invoice JSON can hide characters as <
    except ValueError:
        pass
    return [_readable(text) for text in texts]


def check_suspicious_content(raw_text: str) -> list[str]:
    found = any(p.search(text) for p in PATTERNS for text in readable_texts(raw_text))
    return ["suspicious_content"] if found else []
