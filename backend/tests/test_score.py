"""The eval must not flatter a version: lost documents, prompt examples and wrong prices all have to show."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "eval"))

import score

EVIDENCE = ROOT / "submission" / "evidence"
EXAMPLES = ["dev_001", "dev_002", "dev_003"]
MODEL = "gemini-3.5-flash-lite"


def fields(**changes) -> dict:
    return {"document_type": "invoice", "supplier_name": "Om LLP", "supplier_gstin": "G1", "invoice_number": "A/1",
            "invoice_date": "2026-04-01", "currency": "INR", "subtotal": "100.00", "cgst": "9.00", "sgst": "9.00",
            "igst": "0.00", "round_off": "0.00", "total": "118.00", "bank_account": "0123", "ifsc": "I1",
            "po_number": None, "line_items": [{"description": "Nut", "quantity": "2", "unit_price": "50.00",
                                               "amount": "100.00"}],
            "needs_review": False, "review_reasons": [], "required_approvals": 1, **changes}


BAD = {"needs_review": True, "review_reasons": ["duplicate"]}


def labels(**documents) -> dict:
    return {doc: {"document_id": doc, "expected": expected} for doc, expected in documents.items()}


def prediction(seconds=5.0, tokens=(1000, 100), **changes) -> dict:
    return {**fields(**changes), "usage": {"llm_calls": 1, "input_tokens": tokens[0], "output_tokens": tokens[1],
                                           "cost_inr": 0.0, "latency_ms": int(seconds * 1000)}}


def test_missed_and_unneeded_reviews_are_counted_separately():
    truth = labels(a=fields(**BAD), b=fields(**BAD), c=fields(), d=fields())
    r = score.score(truth, {"a": prediction(), "b": prediction(**BAD), "c": prediction(**BAD), "d": prediction()})
    assert (r["missed"], r["problem_processed"]) == (["a"], 2)
    assert (r["unneeded"], r["good_processed"]) == (["c"], 2)
    assert r["routed_right"] == 2


def test_a_lost_document_is_neither_caught_nor_missed_but_is_wrong():
    r = score.score(labels(a=fields(**BAD), b=fields()), {"b": prediction()})
    assert r["lost"] == ["a"]
    assert (r["missed"], r["problem_processed"]) == ([], 0)
    assert r["routed_right"] == 1
    assert r["by_reason"]["duplicate"] == {"labelled": 1, "raised": 0, "sent_to_review": 0}
    assert r["fields_right"] == (16, 32)


def test_the_right_reason_on_a_document_sent_to_ready_is_still_a_miss():
    """What the starter did on dev_005: it found bank_details_changed and routed the invoice as ready."""
    r = score.score(labels(a=fields(**BAD)), {"a": prediction(needs_review=False, review_reasons=["duplicate"])})
    assert r["missed"] == ["a"]
    assert r["by_reason"]["duplicate"] == {"labelled": 1, "raised": 1, "sent_to_review": 0}


def test_starter_metric_skips_failures_unless_told_not_to():
    truth = labels(a=fields(), b=fields(), c=fields())
    got = {"a": prediction(), "b": prediction(total="1.00", bank_account="9999")}  # it never checks the account
    assert score.starter_field_score(truth, got) == (23, 24)
    assert score.starter_field_score(truth, got, skip=["a"]) == (11, 12)
    assert score.starter_field_score(truth, got, skip=["a"], failures_wrong=True) == (11, 24)


def test_contract_fields_are_exact_but_numbers_compare_by_value():
    starter_style = [{"description": "Nut", "quantity": 2.0, "unit_price": 50.0, "amount": 100.0}]
    r = score.score(labels(a=fields()), {"a": prediction(line_items=starter_style, supplier_name="OM LLP",
                                                         bank_account="9999")})
    assert [(doc, field) for doc, field, *_ in r["wrong_fields"]] == [("a", "supplier_name"), ("a", "bank_account")]


def test_cost_comes_from_the_tokens_not_the_saved_cost():
    """The starter saved ₹0.0 for every Gemini document."""
    truth, got = labels(a=fields()), {"a": prediction(tokens=(1_000_000, 100_000))}
    assert score.score(truth, got, MODEL)["cost_inr"] == pytest.approx((0.30 + 0.25) * 88)
    assert score.score(truth, got, "a-model-with-no-price")["cost_inr"] is None


def test_p50_is_the_median_and_p95_is_a_real_document():
    truth = labels(**{f"d{i:02}": fields() for i in range(1, 21)})
    r = score.score(truth, {f"d{i:02}": prediction(seconds=i) for i in range(1, 21)})
    assert (r["latency_p50"], r["latency_p95"], r["latency_max"]) == (10.5, 19, 20)


@pytest.mark.parametrize("k, n, lowest, highest", [
    (0, 13, 0.0, 0.2058), (0, 59, 0.0, 0.0495), (0, 299, 0.0, 0.00997),  # 1 - 0.05 ** (1 / n)
    (13, 13, 0.7942, 1.0), (5, 10, 0.2224, 0.7776),  # 5/10: the published 90% Clopper-Pearson interval
])
def test_rate_limits(k, n, lowest, highest):
    assert score.rate_limits(k, n) == pytest.approx((lowest, highest), abs=5e-5)


def test_paired_chance():
    assert score.paired_chance(8, 0) == pytest.approx(2 / 2**8)
    assert score.paired_chance(0, 0) == score.paired_chance(3, 3) == 1.0


def test_a_run_that_wrote_nothing_still_gets_a_report():
    """The unmodified starter on Gemini. Its own eval divides by zero here."""
    text = score.report(labels(a=fields(**BAD), b=fields()), {"Starter": {}}, MODEL, [])
    assert "2 of 2" in text and "no score" in text and "0/24 = 0.0%" in text


def test_mismatched_files_are_refused(tmp_path):
    with pytest.raises(ValueError, match="no label: z"):
        score.score(labels(a=fields()), {"z": prediction()})
    twice = tmp_path / "p.jsonl"
    twice.write_text('{"document_id": "a"}\n{"document_id": "a"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="a appears twice"):
        score.load(twice)


def test_the_saved_starter_run_scores_as_reported():
    truth = score.load(ROOT / "data" / "ground_truth" / "dev.jsonl")
    got = score.load(EVIDENCE / "starter_fence_fix" / "predictions_dev.jsonl")
    r = score.score(truth, got, MODEL, EXAMPLES)
    assert (len(r["missed"]), r["problem_processed"], r["lost"]) == (8, 12, ["dev_002", "dev_010"])
    assert (r["starter_metric"], r["starter_metric_honest"]) == ((262, 264), (238, 252))
    assert r["routed_right_unseen"] == (12, 21)


def test_command_line(tmp_path, capsys):
    (tmp_path / "labels.jsonl").write_text(
        json.dumps({"document_id": "a", "expected": fields(**BAD)}), encoding="utf-8")
    (tmp_path / "p.jsonl").write_text(json.dumps({"document_id": "a", **prediction()}), encoding="utf-8")
    base = ["--labels", str(tmp_path / "labels.jsonl"), "--run", f"Mine={tmp_path / 'p.jsonl'}"]
    score.main(base)
    assert "Went to ready: a" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        score.main([*base, "--examples", "nope"])
