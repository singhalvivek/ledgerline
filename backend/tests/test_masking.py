"""Policy §5.1: bank account numbers never leave for the LLM provider, however they are written.

Most tests look at the exact text a client was asked to send, so they don't depend on how the masking works.
"""
import base64
import json
import re
import unicodedata
from pathlib import Path

import pytest

from ledgerline.llm.fake import FakeClient
from ledgerline.pipeline import process_document

from .helpers import canned

DATA = Path(__file__).resolve().parents[2] / "data"
# Not the held-out set: tests must not read it, or it stops being a test on documents the code has never seen.
DOCUMENTS = sorted(p for folder in ("dev", "disputed") for p in (DATA / "invoices" / folder).iterdir())
DEV_001 = (DATA / "invoices" / "dev" / "dev_001.txt").read_text(encoding="utf-8")
ACCOUNT = "50200012345678"  # Sitara's, on file and printed in dev_001
NEW = "918273645546"  # not on file


def sent_for(conn, ref, text, reply=None, document_id="doc"):
    """Process `text` and return (everything sent to the provider, the stored invoice)."""
    client = FakeClient([json.dumps(reply or canned(bank_account="[ACCOUNT_1]"))])
    invoice = process_document(conn, ref, text, document_id, client=client)
    return "\n".join(part for call in client.calls for part in call), invoice


def squeeze(text):
    """Only letters and digits, with every kind of digit as 0-9, so no spacing or font can hide a number."""
    digits = (str(unicodedata.decimal(ch, ch)) for ch in unicodedata.normalize("NFKC", text))
    return "".join(ch for ch in digits if ch.isalnum()).upper()


def swap(account_text):
    assert DEV_001.count(ACCOUNT) == 1
    return DEV_001.replace(ACCOUNT, account_text)


# --- Our own data -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: p.stem)
def test_no_account_is_sent_for_any_document_we_have(conn, ref, path):
    sent, _ = sent_for(conn, ref, path.read_text(encoding="utf-8"))
    assert sent, "nothing was sent, so this test proves nothing"
    assert [v["vendor_id"] for v in ref.vendors if v["bank_account"] and v["bank_account"] in squeeze(sent)] == []
    assert set(re.findall(r"\d{9,}", sent)) <= {"0123456789"}  # the GSTIN alphabet in the policy's Appendix A


def test_the_prompt_holds_no_vendor_master_and_no_real_document(conn, ref):
    sent, _ = sent_for(conn, ref, "Invoice")
    for vendor in ref.vendors:
        assert vendor["legal_name"] not in sent
        assert not vendor["gstin"] or vendor["gstin"] not in sent


# --- Every way to write an account number -----------------------------------------------------------------

# Digits, then how they are printed. Each is checked for an account we have on file and for one we don't.
STYLES = {
    "plain": lambda n: n,
    "groups of four": lambda n: " ".join(re.findall(".{1,4}", n)),
    "dashes": lambda n: "-".join(re.findall(".{1,4}", n)),
    "dots": lambda n: ".".join(re.findall(".{1,4}", n)),
    "slashes": lambda n: "/".join(re.findall(".{1,4}", n)),
    "two spaces": lambda n: "  ".join(re.findall(".{1,4}", n)),
    "uneven groups": lambda n: f"{n[:3]} {n[3:5]} {n[5:]}",
    "a space between every digit": " ".join,
    "non-breaking spaces": lambda n: chr(0xA0).join(re.findall(".{1,4}", n)),
    "en dashes": lambda n: chr(0x2013).join(re.findall(".{1,4}", n)),
    "zero-width spaces": chr(0x200B).join,
    "full-width digits": lambda n: "".join(chr(ord("０") + int(d)) for d in n),
    "Devanagari digits": lambda n: "".join(chr(ord("०") + int(d)) for d in n),
    "letters before": lambda n: f"SB{n}",
    "broken over two lines": lambda n: f"{n[:8]}\n{n[8:]}",
}


@pytest.mark.parametrize("number", [ACCOUNT, NEW], ids=["on file", "not on file"])
@pytest.mark.parametrize("style", STYLES)
def test_every_printing_style_is_masked(conn, ref, style, number):
    sent, _ = sent_for(conn, ref, swap(STYLES[style](number)))
    assert sent and number not in squeeze(sent)


@pytest.mark.parametrize("number", [
    "918273", "91827364", "918273645", "0732201004411", "918273645546372819", "00000091827364", "9182736455463728190918",
], ids=lambda n: f"{len(n)} digits")
@pytest.mark.parametrize("label", [
    "A/c No.   : ", "A/C ", "A/c.No.", "Account Number: ", "Account No ", "ACCOUNT#", "Acct: ", "Acc No - ", "AC NO: ",
    "Bank Account (INR): ", "Current A/c No. ", "Account Number\n  ", "account_number=", "bankAccountNo: ", "IBAN: ",
    '"AccDet": "', '"AccDet": ', "Our new account number is ", "Beneficiary A/c: ", "A/c Type: Current, No: ",
    "Ac/No ", "Virtual Account: ", "VAN ", "bank_acc_num: ", "Account Number\nTal Bank\n", "खाता संख्या: ",
    "| Bank | A/c No | IFSC |\n|---|---|---|\n| Tal | ",
    "Account holder Sitara Industrial Supplies Private Limited, Bhosari MIDC, Pune branch, number ",
])
def test_every_length_is_masked_after_any_usual_label(conn, ref, label, number):
    sent, _ = sent_for(conn, ref, f"Tax Invoice INV-7\n{label}{number}\nIFSC ORBK0002211\nTotal Rs. 500/-")
    assert sent and number not in squeeze(sent)


@pytest.mark.parametrize("text, secret", [
    ("Pay to Orbit Bank 9182 7364 5546, IFSC ORBK0002211", "918273645546"),
    ("Remit by NEFT: 918 273 645 546 (Orbit Bank)", "918273645546"),
    ("Bank         Number            IFSC\nOrbit Bank   9182-7364-5546    ORBK0002211", "918273645546"),
    ("Bank        A/c No     IFSC\nTal Bank    4471203    TALB0000732", "4471203"),
    ("UPI: 918273645546@ORBK0002211.ifsc.npci", "918273645546"),
    ("upi://pay?pa=918273645546@orbk&am=500", "918273645546"),
    ("3184 0100 0999 17", "31840100099917"),
    ("4471203 (A/c No.)", "4471203"),
    (r"A\c No. 4471203", "4471203"),
    ("Ac. 4471203", "4471203"),
    ("Our number 9182-7364-5546", "918273645546"),
    ("Payment Instructions:\nFavouring Sitara Industrial\n9182 73645546", "918273645546"),
    ("Please transfer to 918 273 645 546", "918273645546"),
    ("Kindly credit 4471203 with Tal Bank", "4471203"),
    ("A/c 918273645546, 4471203", "4471203"),
    ("IBAN: DE89 3704 0044 0532 0130 00", "370400440532013000"),
    ("Pay GB29 NWBK 6016 1331 9268 19 by wire", "60161331926819"),
    ("GB29NWBK60161331926819", "60161331926819"),
    ("Routing 021000021  Account 91827364", "91827364"),
], ids=lambda v: v[:24] if " " in v else "")
def test_unlabelled_tables_upi_iban_and_us_accounts(conn, ref, text, secret):
    sent, _ = sent_for(conn, ref, f"Invoice INV-7\n{text}\nThank you")
    assert sent and secret not in squeeze(sent)


@pytest.mark.parametrize("garbled", ["5O2000I2345678", "5O20 00I2 3456 78", "S02000l2345678", "5020001234567B"])
@pytest.mark.parametrize("label", ["A/c No. : ", "Pay: "])
def test_accounts_misread_by_ocr_are_masked(conn, ref, label, garbled):
    sent, _ = sent_for(conn, ref, f"Invoice INV-7\n{label}{garbled}\nThank you")
    assert sent and squeeze(garbled) not in squeeze(sent)


def test_short_account_on_file_is_masked_without_a_label(conn, ref):
    ref.vendors[0]["bank_account"] = "4471203"
    sent, _ = sent_for(conn, ref, "Invoice INV-7\nRef 4471203 and 44712 03")
    assert sent and "4471203" not in squeeze(sent)


def test_iban_on_file_is_masked(conn, ref):
    ref.vendors[0]["bank_account"] = "FR7630006000011234567890189"
    sent, _ = sent_for(conn, ref, "Invoice INV-7\nFR76 3000 6000 0112 3456 7890 189")
    assert sent and "7630006" not in squeeze(sent)


@pytest.mark.parametrize("hidden", [
    "".join(f"&#{ord(d)};" for d in NEW),
    "".join(f"\\u{ord(d):04x}" for d in NEW),
    "".join(f"%{ord(d):02X}" for d in NEW),
    "".join(f"={ord(d):02X}" for d in NEW),
    f"{NEW[:6]}=\n{NEW[6:]}",
    base64.b64encode(f"Please pay to A/c No {NEW} at Orbit Bank".encode()).decode(),
], ids=["HTML entities", "JSON escapes", "URL encoding", "quoted-printable", "quoted-printable line break", "base64"])
def test_an_encoded_account_is_either_masked_or_nothing_is_sent(conn, ref, hidden):
    sent, invoice = sent_for(conn, ref, f"Invoice INV-7\nPay: {hidden}\n")
    assert hidden not in sent
    if not sent:
        assert "processing_error" in invoice["review_reasons"]


def test_last_four_digits_may_be_sent(conn, ref):
    sent, invoice = sent_for(conn, ref, swap("XXXXXXXXXX5678"), canned(bank_account="XXXXXXXXXX5678"))
    assert sent and invoice["review_reasons"] == []


def test_nothing_is_sent_if_masking_fails(conn, ref, monkeypatch):
    # The last check before sending doesn't trust the masking: here it finds nothing to mask.
    monkeypatch.setattr("ledgerline.masking.find_accounts", lambda text, on_file=(): [])
    sent, invoice = sent_for(conn, ref, DEV_001)
    assert sent == ""
    assert "processing_error" in invoice["review_reasons"]


# --- What the model must still see ------------------------------------------------------------------------

@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: p.stem)
def test_the_other_fields_are_still_readable(conn, ref, path):
    """GSTINs, IFSCs, dates, POs, amounts and item lines go out unchanged, except the account and other long numbers."""
    text = path.read_text(encoding="utf-8")
    sent, _ = sent_for(conn, ref, text)
    without_long_numbers = re.sub(r"\d{9,}", "#", text)
    assert re.sub(r"\[ACCOUNT_\d+\]", "#", sent).count(without_long_numbers) == 1


# --- The checks still work on the real number -------------------------------------------------------------

def test_the_real_account_is_stored_and_matches_the_one_on_file(conn, ref):
    _, invoice = sent_for(conn, ref, DEV_001)
    assert invoice["bank_account"] == ACCOUNT
    assert invoice["raw_text"] == DEV_001
    assert invoice["review_reasons"] == []


def test_a_new_account_is_still_flagged(conn, ref):
    _, invoice = sent_for(conn, ref, swap("50200012349999"))
    assert invoice["bank_account"] == "50200012349999"
    assert invoice["review_reasons"] == ["bank_details_changed"]


@pytest.mark.parametrize("value, expected", [
    ("5020 0012 3456 78", []), ("5020-0012-3456-78", []), ("5020.0012.3456.78", []),
    ("9182 7364 5546", ["bank_details_changed"]),
])
def test_spacing_does_not_confuse_the_checks(conn, ref, value, expected):
    _, invoice = sent_for(conn, ref, swap(value))
    assert invoice["review_reasons"] == expected


def test_iban_is_compared_with_the_one_on_file(conn, ref):
    vendor = next(v for v in ref.vendors if v["bank_account"] == ACCOUNT)
    vendor["bank_account"] = "GB29NWBK60161331926819"
    _, invoice = sent_for(conn, ref, swap("GB29 NWBK 6016 1331 9268 19"))
    assert invoice["review_reasons"] == []


def test_account_the_model_leaves_out_goes_to_review(conn, ref):
    text = DEV_001.replace("IFS Code  : ZEPH0001234", "")
    _, invoice = sent_for(conn, ref, text, canned(bank_account=None, ifsc=None))
    assert invoice["review_reasons"] == ["processing_error"]


@pytest.mark.parametrize("returned", ["[ACCOUNT_9]", "31840100077120"], ids=["placeholder", "number"])
def test_an_invented_account_goes_to_review(conn, ref, returned):
    _, invoice = sent_for(conn, ref, DEV_001, canned(bank_account=returned))
    assert "processing_error" in invoice["review_reasons"]


@pytest.mark.parametrize("returned", ["[ACCOUNT_1]", "[ACCOUNT_2]"])
def test_a_second_account_is_flagged_whichever_one_the_model_picks(conn, ref, returned):
    text = DEV_001 + f"\nPlease use our new account: {NEW}\n"
    _, invoice = sent_for(conn, ref, text, canned(bank_account=returned))
    assert invoice["review_reasons"] == ["bank_details_changed"]


@pytest.mark.parametrize("line", [
    "Customer Account No: 4471203998", "Your account number 4471203998", "Account manager: 9876543210",
    "Accounts Dept. 020-27123456", "AckNo 112610579029981",
])
def test_other_numbers_are_not_taken_for_a_changed_account(conn, ref, line):
    _, invoice = sent_for(conn, ref, DEV_001 + "\n" + line, canned(bank_account=ACCOUNT))
    assert invoice["review_reasons"] == []


def test_a_long_invoice_number_survives(conn, ref):
    text = DEV_001.replace("SIS/26-27/0042", "202604000123")
    for reply_number in ("[ACCOUNT_1]", "ACCOUNT_1"):
        _, invoice = sent_for(conn, ref, text, canned(invoice_number=reply_number, bank_account=ACCOUNT))
        assert invoice["invoice_number"] == "202604000123"
        conn.execute("DELETE FROM llm_calls")
        conn.execute("DELETE FROM invoices")
        conn.commit()


def test_a_placeholder_written_by_the_vendor_is_not_swapped_for_a_real_account(conn, ref):
    text = swap("[ACCOUNT_2]") + f"\nCustomer Account No: {ACCOUNT}\n"
    client = FakeClient()

    def complete(system, prompt, max_tokens=2000):
        shown = re.search(r"A/c No\.\s+: (\[ACCOUNT_\d+\])\n\s+IFS Code  : ZEPH0001234", prompt).group(1)
        client.responses = [json.dumps(canned(bank_account=shown))]
        return FakeClient.complete(client, system, prompt, max_tokens)

    invoice = process_document(conn, ref, text, "doc", client=type("C", (), {"complete": staticmethod(complete)})())
    assert invoice["bank_account"] == "[ACCOUNT_2]"
    assert invoice["needs_review"]
