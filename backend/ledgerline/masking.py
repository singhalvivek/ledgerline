"""Keep bank account numbers away from the LLM provider (policy §5.1).

Every account in the document is swapped for a placeholder such as [ACCOUNT_1] before the prompt is sent, and
swapped back in the reply. The real number never leaves, and the checks still compare the real number.

When in doubt, mask: a placeholder around an ordinary number costs nothing, because it is swapped back in
every field. So phone numbers and long reference numbers are hidden too.
"""
from __future__ import annotations

import base64
import binascii
import html
import quopri
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote


class AccountLeak(Exception):
    """An account number is still in the prompt, so it must not be sent. Never put the number in the message."""


PLACEHOLDER = re.compile(r"\[ACCOUNT_\d+\]")
RETURNED_PLACEHOLDER = re.compile(r"\[?\bACCOUNT_(\d+)\b\]?", re.IGNORECASE)
HIDDEN = "\x00"  # stands for text that is already masked

MISREAD = {"O": "0", "Q": "0", "I": "1", "L": "1", "|": "1", "Z": "2", "S": "5", "B": "8"}  # common OCR slips
SEPARATORS = " \t\n-._/,'="

LABEL = re.compile(
    r"accounts?(?=[\W_]*(?:nos?|num|id|det|#|:|=|$))|account(?!s)|acc?t(?![a-z])|acctno|accnt|accdet|accno|"
    r"\ba\s?[/\\]\s?c|\ba\.c\.|\bac\.|\baccunt|\bacount|\b(?:savings|current|escrow|ca|sb)\s+(?:nos?\b|num)|\bescrow\b|"
    r"(?<![a-z])acc?(?=[./_\s]*(?:nos?(?![a-z])|num|[#:]))|\biban\b|\bvan\b|"
    r"खात|ખાતા|ਖਾਤਾ|খাতা|অ্যাকাউন্ট|கணக்கு|ఖాతా|ಖಾತೆ|അക്കൗണ്ട്", re.IGNORECASE | re.MULTILINE)
BANK_WORD = re.compile(r"\b(?:bank|bankers?|payment|favou?r(?:ing)?|rtgs|ifsc?|ifs code|neft|rtgs|imps|upi|swift|bic|iban|beneficiary|"
                       r"remit|wire|pay|credit|cr|transfer|deposit)\b|"
                       r"account(?!s)|\ba/c", re.IGNORECASE)

# Not account numbers. Leaving them readable helps the model.
ORDINARY = re.compile(
    r"(?<![A-Z0-9])(?:"
    r"[A-Z]{4}0[A-Z0-9]{6}"                                         # IFSC
    r"|\d{2}[A-Z]{5}[A-Z0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]"              # GSTIN
    r"|[A-Z]{5}\d{4}[A-Z]"                                          # PAN
    r"|(?:0?[1-9]|[12]\d|3[01])(?P<s>[/.\-])(?:0?[1-9]|1[0-2])(?P=s)(?:19|20)\d\d"  # 25/04/2026
    r"|(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:19|20)\d\d"   # 04/25/2026
    r"|(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"     # 2026-04-25
    r")(?![A-Z0-9])"
    r"|(?<![\d.,])\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?(?![\d,]|\.\d)"  # 1,23,456.78
    r"|(?<![\d.,])\d{1,8}\.\d{1,2}(?![\d.])", re.IGNORECASE)        # 23458.00

WORD = re.compile(r"[A-Za-z0-9|]+")
# Split by spaces, only groups of four count: "8482 100 1450" may be an HSN code, a quantity and a rate.
GROUPS = re.compile(r"(?<![\w.,/\-])(?:\d{4}(?:[ \-]\d{4}){2,}(?:[ \-]\d{1,4})?|\d{3,}(?:-\d+)+)(?![\w]|[.,]\d)")
IBAN_START = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?=[ \-]?[A-Z0-9])", re.IGNORECASE)

Span = tuple[int, int]


def _fold(text: str) -> tuple[str, list[int]]:
    """The text with ordinary digits, spaces and dashes and no invisible characters, and where each came from."""
    out, index = [], []
    for i, ch in enumerate(text):
        if unicodedata.category(ch) == "Cf":
            continue
        digit = unicodedata.decimal(ch, None)
        if digit is not None:
            ch = str(digit)
        elif ch != "\n" and ch.isspace():
            ch = " "
        elif unicodedata.category(ch) == "Pd" or ch == "−":
            ch = "-"
        elif len(plain := unicodedata.normalize("NFKC", ch)) == 1:
            ch = plain
        out.append(ch)
        index.append(i)
    return "".join(out), index


def _digits(text: str) -> int:
    return sum(ch.isdigit() for ch in text)


def _number_like(word: str) -> bool:
    """Digits, possibly with a few letters OCR confuses with digits."""
    return any(ch.isdigit() for ch in word) and all(ch.isdigit() or ch.upper() in MISREAD for ch in word)


def _size(text: str) -> int:
    """How many digits, counting letters in number-like words as misread digits."""
    return sum(len(w) if _number_like(w) else _digits(w) for w in WORD.findall(text))


def _on_file(text: str, accounts: list[str]) -> list[Span]:
    """Accounts we hold, in any spacing and with OCR slips."""
    places = [i for i, ch in enumerate(text) if ch not in SEPARATORS]
    printed = "".join(text[i].upper() if len(text[i].upper()) == 1 else "?" for i in places)
    as_digits = "".join(MISREAD.get(ch, ch) for ch in printed)
    spans = []
    for account in accounts:
        wanted = "".join(ch for ch in account.upper() if ch.isalnum())
        if _digits(wanted) < 5:  # up to four digits may be sent (§5.1), and would match any amount
            continue
        if len(wanted) < 9:
            pattern = r"[ \-]?".join(map(re.escape, wanted))
            spans += [m.span() for m in re.finditer(rf"(?<![A-Z0-9.,]){pattern}(?![A-Z0-9]|[.,]\d)", text, re.I)]
            continue
        for stream, needle in ((printed, wanted), (as_digits, "".join(MISREAD.get(ch, ch) for ch in wanted))):
            start = stream.find(needle)
            while start >= 0:
                spans.append((places[start], places[start + len(needle) - 1] + 1))
                start = stream.find(needle, start + 1)
    return spans


def _ibans(text: str) -> list[Span]:
    """IBANs, recognised by their own checksum."""
    spans = []
    for match in IBAN_START.finditer(text):
        places = []
        for i in range(match.start(), min(len(text), match.start() + 48)):
            if text[i].isascii() and text[i].isalnum():
                places.append(i)
            elif text[i] not in " -":
                break
        for length in range(min(34, len(places)), 14, -1):
            value = "".join(text[i] for i in places[:length]).upper()
            if int("".join(str(int(ch, 36)) for ch in value[4:] + value[:4])) % 97 == 1:
                spans.append((places[0], places[length - 1] + 1))
                break
    return spans


def _numbers(text: str, start: int, end: int, least: int, strict: bool) -> list[Span]:
    """Numbers of at least `least` digits in text[start:end], joining groups split by one or two separators.

    `strict` takes only number-like words; otherwise (right after an account label) letters may be mixed in.
    """
    ordinary = [m.span() for m in ORDINARY.finditer(text, max(0, start - 20), min(len(text), end + 20))]
    groups: list[list[int]] = []
    for word in WORD.finditer(text, start, end):
        a, b = word.span()
        if any(a < y and x < b for x, y in ordinary):
            groups.append([b, b])  # breaks a run
        elif _number_like(word.group()) or (not strict and _digits(word.group()) >= 3):
            between = text[groups[-1][1]:a] if groups else None
            if between and len(between) <= 2 and not set(between) - set(SEPARATORS) and groups[-1][0] < groups[-1][1]:
                groups[-1][1] = b
            else:
                groups.append([a, b])
        else:
            groups.append([b, b])
    return [(a, b) for a, b in groups if _size(text[a:b]) >= least]


def _labelled(text: str) -> list[Span]:
    """Numbers beside a label such as "A/c No.", or, if its line has none, on the next lines (tables)."""
    spans = []
    lines = [m.span() for m in re.finditer(r"[^\n]+", text) if re.search(r"[\w\x00]", m.group())]
    for n, (line_start, line_end) in enumerate(lines):
        found: list[Span] = []
        labels = list(LABEL.finditer(text, line_start, line_end))
        for label in labels:
            # E-invoice JSON can be one very long line, so only look nearby, without cutting a number in half.
            start, end = max(line_start, label.start() - 40), min(line_end, label.end() + 120)
            while start > line_start and text[start - 1].isalnum():
                start -= 1
            while end < line_end and text[end].isalnum():
                end += 1
            found += _numbers(text, start, label.start(), 5, strict=False)
            found += _numbers(text, label.end(), end, 5, strict=False)
        if labels and not found and HIDDEN not in text[line_start:line_end]:
            for start, end in lines[n + 1:n + 4]:
                found = _numbers(text, start, end, 5, strict=False)
                if found or HIDDEN in text[start:end]:
                    break
        spans += found
    return spans


def _near_bank_words(text: str) -> list[Span]:
    """Numbers of six digits or more, spaced out or not, on a line about payment or on the two lines after it."""
    spans, position, close = [], 0, 0
    for line in text.split("\n"):
        close = 3 if BANK_WORD.search(line) else close - 1
        if close > 0:
            for start, end in _numbers(text, position, position + len(line), 6, strict=True):
                reference = re.search(r"[A-Za-z][-/]$", text[position:start])  # the end of OF-26-0398 or VL/2026/118
                if not reference or _size(text[start:end]) >= 9:
                    spans.append((start, end))
        position += len(line) + 1
    return spans


def _long_numbers(text: str) -> list[Span]:
    """Nine digits or more in a row: every Indian account number is 9 to 18 digits."""
    spans = [m.span() for m in re.finditer(r"\d{9,}", text)]
    spans += [m.span() for m in WORD.finditer(text)
              if len(m.group()) >= 9 and _number_like(m.group()) and _digits(m.group()) >= 5]
    return spans + [m.span() for m in GROUPS.finditer(text) if _digits(m.group()) >= 9]


def find_accounts(text: str, on_file: list[str] | tuple[str, ...] = ()) -> list[Span]:
    """Where bank account numbers are, or may be, as (start, end) positions in `text`."""
    folded, index = _fold(PLACEHOLDER.sub(lambda m: HIDDEN * len(m.group()), text))
    spans = (_on_file(folded, list(on_file)) + _long_numbers(folded) + _ibans(folded) + _labelled(folded)
             + _near_bank_words(folded))
    merged: list[Span] = []
    for start, end in sorted((index[a], index[b - 1] + 1) for a, b in spans):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


@dataclass
class Masked:
    """A document that is safe to send, and the numbers needed to undo the masking. Those stay in memory."""
    text: str
    originals: list[str] = field(default_factory=list)

    def restore(self, value):
        """Put the real numbers back, in every string of the model's reply."""
        if isinstance(value, dict):
            return {key: self.restore(child) for key, child in value.items()}
        if isinstance(value, list):
            return [self.restore(child) for child in value]
        return RETURNED_PLACEHOLDER.sub(self._original, value) if isinstance(value, str) else value

    def _original(self, match: re.Match) -> str:
        number = int(match.group(1))
        if not 1 <= number <= len(self.originals):
            raise ValueError(f"the reply uses {match.group()}, which is not in the document")
        return self.originals[number - 1]


def mask(text: str, on_file: list[str] | tuple[str, ...] = ()) -> Masked:
    """Replace every account number in the document with a placeholder."""
    originals: list[str] = []

    def placeholder(original: str) -> str:
        if original not in originals:
            originals.append(original)
        return f"[ACCOUNT_{originals.index(original) + 1}]"

    # A placeholder the vendor typed would otherwise be swapped for a real number from elsewhere in the document.
    pieces, position = [], 0
    spans = sorted([(m.start(), m.end()) for m in PLACEHOLDER.finditer(text)] + find_accounts(text, on_file))
    for start, end in spans:
        pieces += [text[position:start], placeholder(text[start:end])]
        position = end
    return Masked("".join([*pieces, text[position:]]), originals)


def _decoded(text: str) -> list[str]:
    """The text with common encodings undone. A model can read these, so masking has to hold for them too."""
    versions = [
        html.unescape(text),
        unquote(text),
        re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text),
        quopri.decodestring(text.encode("utf-8")).decode("utf-8", errors="replace"),
    ]
    for block in re.findall(r"[A-Za-z0-9+/]{4}(?:[A-Za-z0-9+/]|\r?\n(?=[A-Za-z0-9+/])){12,}={0,2}", text):
        packed = "".join(block.split()).rstrip("=")
        try:
            data = base64.b64decode(packed + "=" * (-len(packed) % 4))
        except binascii.Error:
            continue
        versions.append(data.decode("utf-8", errors="replace"))
    return [version for version in versions if version != text]


def check_safe_to_send(document: str, prompt: str, on_file: list[str] | tuple[str, ...]) -> None:
    """Last check before sending. It searches again, separately from mask(), and raises if anything is left."""
    blank = PLACEHOLDER.sub(HIDDEN, document)
    for version in (blank, *_decoded(blank)):
        folded, _ = _fold(version)
        if _long_numbers(folded):
            raise AccountLeak("nothing was sent: a number that may be a bank account is still in the document")
    long_accounts = [account for account in on_file if _digits(account) >= 9]
    if _on_file(_fold(PLACEHOLDER.sub(HIDDEN, prompt))[0], long_accounts):
        raise AccountLeak("nothing was sent: a bank account on file is still in the prompt")


# An account that is clearly presented as the one to pay: label, then only filler words, then the number.
SHOWN = re.compile(
    r"(?:\b(?P<other>customer|consumer|client|buyer|your|card|loan|debit)(?:'s)?\s+(?:bank\s+)?)?"
    r"(?:\baccount|\bacct|accdet|\ba\s?/\s?c|\ba\.c\.|\bacc?(?=\.?\s*(?:no|num|[#:]))|\biban)"
    r"(?:[\s\W_]|(?:nos?|num|number|det|details|is|inr|current|savings|type|bank|the|new|changed|updated|now|to|"
    r"ifsc?|code)(?![a-z]))*?"
    r"(?P<number>(?:[A-Z]{2}\d{2}(?:[ \-]?[A-Z0-9]{4}){2,7}(?:[ \-]?[A-Z0-9]{1,3})?(?![A-Z0-9]))"
    r"|\d{9,}|\d(?:[ \-./]?\d){8,})", re.IGNORECASE)


def accounts_shown(text: str) -> list[str]:
    """Full account numbers the document labels as a bank account, other than Meridian's own with the vendor."""
    return [m["number"] for m in SHOWN.finditer(_fold(text)[0]) if not m["other"]]
