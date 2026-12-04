"""Score saved predictions against labels: routing first, then reasons, fields, cost and response time.

Reads files only and never calls a provider. Usage (from backend/):

    python eval/score.py --labels ../data/ground_truth/dev.jsonl --model gemini-3.5-flash-lite \
        --examples dev_001,dev_002,dev_003 --run "Starter=<predictions.jsonl>" --run "Mine=<predictions.jsonl>"

A document with no line in a predictions file is "lost": never counted as reviewed, and wrong in every score
marked "failures wrong".
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_eval import FIELDS as STARTER_FIELDS  # its own 12 fields and comparison
from run_eval import _norm as starter_norm

from ledgerline.config import USD_TO_INR
from ledgerline.llm.pricing import cost_usd

TEXT_FIELDS = ["document_type", "supplier_name", "supplier_gstin", "invoice_number", "invoice_date", "currency",
               "bank_account", "ifsc", "po_number"]
MONEY_FIELDS = ["subtotal", "cgst", "sgst", "igst", "round_off", "total"]
CONTRACT_FIELDS = [*TEXT_FIELDS, *MONEY_FIELDS, "line_items"]

# docs/PRODUCT_BRIEF.md and the CFO's email. The dev set is far richer in problems than production.
MONTHLY_DOCUMENTS = 3000
PROBLEM_SHARE = 26 / 200
REVIEW_COST_INR = 85


def load(path: str | Path) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                if row["document_id"] in rows:
                    raise ValueError(f"{path}: {row['document_id']} appears twice")
                rows[row["document_id"]] = row
    return rows


# --- how much a small sample can show -------------------------------------------------------------------------

def _binomial_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def rate_limits(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Exact (Clopper-Pearson) lowest and highest true rate that fits k out of n, each at `confidence`."""
    if n == 0:
        return 0.0, 1.0
    alpha = 1 - confidence

    def solve(is_below) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if is_below(middle) else (low, middle)
        return low

    lowest = 0.0 if k == 0 else solve(lambda p: 1 - _binomial_cdf(k - 1, n, p) < alpha)
    highest = 1.0 if k == n else solve(lambda p: _binomial_cdf(k, n, p) > alpha)
    return lowest, highest


def paired_chance(only_first: int, only_second: int) -> float:
    """Exact McNemar test: the chance of a split at least this uneven if neither version were better."""
    n = only_first + only_second
    if n == 0:
        return 1.0
    return min(1.0, 2 * _binomial_cdf(min(only_first, only_second), n, 0.5))


def p95(values: list[float]) -> float:
    """The slowest of the fastest 95%: always a real document, not a value between two."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


# --- scoring --------------------------------------------------------------------------------------------------

def _number(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _same_field(field: str, got, expected) -> bool:
    """Exact and case-sensitive for text; by value for amounts, so 12.0 equals "12"."""
    if field == "line_items":
        got, expected = got or [], expected or []
        return len(got) == len(expected) and all(
            g["description"] == e["description"]
            and all(_number(g[k]) == _number(e[k]) for k in ("quantity", "unit_price", "amount"))
            for g, e in zip(got, expected)
        )
    if field in MONEY_FIELDS:
        return _number(got) == _number(expected)
    return got == expected


def starter_field_score(labels: dict, predictions: dict, skip=(), failures_wrong: bool = False) -> tuple[int, int]:
    """The handover's metric: 12 fields, compared the starter's way. It leaves failed documents out."""
    correct = total = 0
    for doc, label in labels.items():
        if doc in skip or (doc not in predictions and not failures_wrong):
            continue
        total += len(STARTER_FIELDS)
        if doc in predictions:
            got, expected = predictions[doc], label["expected"]
            correct += sum(starter_norm(got.get(f)) == starter_norm(expected.get(f)) for f in STARTER_FIELDS)
    return correct, total


def score(labels: dict, predictions: dict, model: str | None = None, examples=()) -> dict:
    unknown = sorted(set(predictions) - set(labels))
    if unknown:
        raise ValueError(f"predictions for documents that have no label: {', '.join(unknown)}")
    expected = {doc: row["expected"] for doc, row in labels.items()}
    problem = [d for d in expected if expected[d]["needs_review"]]
    good = [d for d in expected if not expected[d]["needs_review"]]
    written = [d for d in expected if d in predictions]
    unseen = [d for d in expected if d not in examples]

    def routed_right(doc: str) -> bool:
        return doc in predictions and predictions[doc]["needs_review"] == expected[doc]["needs_review"]

    reasons: dict[str, dict] = {}
    for doc in problem:
        for code in expected[doc]["review_reasons"]:
            entry = reasons.setdefault(code, {"labelled": 0, "raised": 0, "sent_to_review": 0})
            entry["labelled"] += 1
            if doc in predictions:
                entry["raised"] += code in predictions[doc]["review_reasons"]
                entry["sent_to_review"] += predictions[doc]["needs_review"]

    wrong_fields = [(d, f, predictions[d].get(f), expected[d].get(f)) for d in written for f in CONTRACT_FIELDS
                    if not _same_field(f, predictions[d].get(f), expected[d].get(f))]
    usage = [predictions[d]["usage"] for d in written]
    # Worked out from the recorded tokens: the starter's own cost_inr is wrong (0.0 for Gemini).
    costs = [cost_usd(model, u["input_tokens"], u["output_tokens"]) for u in usage] if model else []
    latencies = sorted(u["latency_ms"] / 1000 for u in usage)

    return {
        "documents": len(expected),
        "lost": [d for d in expected if d not in predictions],
        "problem_processed": sum(d in predictions for d in problem),
        "good_processed": sum(d in predictions for d in good),
        "missed": [d for d in problem if d in predictions and not predictions[d]["needs_review"]],
        "unneeded": [d for d in good if d in predictions and predictions[d]["needs_review"]],
        "processing_error": [d for d in written if "processing_error" in predictions[d]["review_reasons"]],
        "routed_right": sum(map(routed_right, expected)),
        "routed_right_unseen": (sum(map(routed_right, unseen)), len(unseen)),
        "reasons_exact": sum(set(predictions[d]["review_reasons"]) == set(expected[d]["review_reasons"])
                             for d in written),
        "approvals_wrong": [d for d in written
                            if predictions[d]["required_approvals"] != expected[d]["required_approvals"]],
        "by_reason": reasons,
        "wrong_fields": wrong_fields,
        "fields_right": (len(written) * len(CONTRACT_FIELDS) - len(wrong_fields),
                         len(expected) * len(CONTRACT_FIELDS)),
        "starter_metric": starter_field_score(labels, predictions),
        "starter_metric_unseen": starter_field_score(labels, predictions, examples),
        "starter_metric_honest": starter_field_score(labels, predictions, examples, failures_wrong=True),
        "calls_per_document": statistics.mean(u["llm_calls"] for u in usage) if usage else None,
        "tokens_per_document": (statistics.mean(u["input_tokens"] for u in usage),
                                statistics.mean(u["output_tokens"] for u in usage)) if usage else None,
        "cost_inr": statistics.mean(costs) * USD_TO_INR if costs and None not in costs else None,
        "latency_p50": statistics.median(latencies) if latencies else None,
        "latency_p95": p95(latencies) if latencies else None,
        "latency_max": latencies[-1] if latencies else None,
    }


def compare(labels: dict, first: dict, second: dict) -> dict:
    """Missed reviews on the documents both versions processed, paired document by document."""
    both = [d for d, row in labels.items() if row["expected"]["needs_review"] and d in first and d in second]
    only_first = [d for d in both if not first[d]["needs_review"] and second[d]["needs_review"]]
    only_second = [d for d in both if first[d]["needs_review"] and not second[d]["needs_review"]]
    return {"documents": len(both), "only_first_missed": only_first, "only_second_missed": only_second,
            "chance": paired_chance(len(only_first), len(only_second))}


# --- report ---------------------------------------------------------------------------------------------------

def _percent(pair: tuple[int, int]) -> str:
    return f"{pair[0]}/{pair[1]} = {pair[0] / pair[1]:.1%}" if pair[1] else "no score"


def _rate(k: int, n: int) -> str:
    if n == 0:
        return "none processed"
    lowest, highest = rate_limits(k, n)
    return f"{k} of {n} ({lowest:.0%} to {highest:.0%})"


def _ids(documents: list[str]) -> str:
    return ", ".join(documents) or "none"


def _show(value, form: str) -> str:
    return "n/a" if value is None else form.format(value)


def _monthly(k: int, n: int, documents: float, rupees: int | None = None) -> str:
    if n == 0:
        return "n/a"
    lowest, highest = (limit * documents for limit in rate_limits(k, n))
    text = f"{lowest:,.0f} to {highest:,.0f}"
    return text + (f" (₹{lowest * rupees:,.0f} to ₹{highest * rupees:,.0f})" if rupees else "")


RANGES_NOTE = (
    "Ranges are the lowest and highest true rate that still fit the count, each at 95% confidence. They assume these "
    "documents are a fair sample. Rates leave lost documents out; response times cover only documents with a line."
)


def report(labels: dict, runs: dict[str, dict], model: str | None, examples: list[str]) -> str:
    results = {name: score(labels, predictions, model, examples) for name, predictions in runs.items()}
    problem_docs = MONTHLY_DOCUMENTS * PROBLEM_SHARE
    good_docs = MONTHLY_DOCUMENTS - problem_docs

    rows = [
        ("**Needed review, went to ready**", lambda r: _rate(len(r["missed"]), r["problem_processed"])),
        ("**Good, went to review**", lambda r: _rate(len(r["unneeded"]), r["good_processed"])),
        ("Lost (no line written)", lambda r: f"{len(r['lost'])} of {r['documents']}"),
        ("Sent to review with `processing_error`", lambda r: f"{len(r['processing_error'])} of {r['documents'] - len(r['lost'])} written"),
        ("Routed correctly, lost = wrong", lambda r: _percent((r["routed_right"], r["documents"]))),
        ("Same, prompt examples left out", lambda r: _percent(r["routed_right_unseen"])),
        ("Review reasons exactly right, lost = wrong", lambda r: f"{r['reasons_exact']} of {r['documents']}"),
        ("Required approvals wrong", lambda r: f"{len(r['approvals_wrong'])} of {r['documents'] - len(r['lost'])} written"),
        ("All 16 contract fields, exact, lost = wrong", lambda r: _percent(r["fields_right"])),
        ("Starter's metric: 12 fields, failures skipped", lambda r: _percent(r["starter_metric"])),
        ("Same, prompt examples left out", lambda r: _percent(r["starter_metric_unseen"])),
        ("Same, examples left out and failures wrong", lambda r: _percent(r["starter_metric_honest"])),
        ("Model calls per document", lambda r: _show(r["calls_per_document"], "{:.1f}")),
        ("Tokens per document, in / out", lambda r: "n/a" if r["tokens_per_document"] is None else
         "{:,.0f} / {:,.0f}".format(*r["tokens_per_document"])),
        ("Cost per document, list price", lambda r: _show(r["cost_inr"], "₹{:.2f}")),
        ("Response time p50 / p95 / slowest", lambda r: "n/a" if r["latency_p50"] is None else
         f"{r['latency_p50']:.1f} s / {r['latency_p95']:.1f} s / {r['latency_max']:.1f} s"),
        ("A month: problem documents sent to ready",
         lambda r: _monthly(len(r["missed"]), r["problem_processed"], problem_docs)),
        ("A month: good documents sent to review",
         lambda r: _monthly(len(r["unneeded"]), r["good_processed"], good_docs, REVIEW_COST_INR)),
    ]
    lines = ["| | " + " | ".join(results) + " |", "|---|" + "---|" * len(results)]
    lines += ["| " + " | ".join([title, *(cell(r) for r in results.values())]) + " |" for title, cell in rows]
    lines += [
        "",
        RANGES_NOTE,
        f"A month is {MONTHLY_DOCUMENTS:,} documents, {PROBLEM_SHARE:.0%} with a problem, ₹{REVIEW_COST_INR} a review.",
        "",
        "Labelled reason: raised / sent to review for any reason, out of the documents with that label.",
        "",
        "| Reason | Documents | " + " | ".join(results) + " |",
        "|---|---|" + "---|" * len(results),
    ]
    for code in sorted({c for r in results.values() for c in r["by_reason"]}):
        entries = [r["by_reason"][code] for r in results.values()]
        lines.append(f"| `{code}` | {entries[0]['labelled']} | "
                     + " | ".join(f"{e['raised']} / {e['sent_to_review']}" for e in entries) + " |")
    for name, r in results.items():
        lines += ["", f"**{name}**", "", f"- Went to ready: {_ids(r['missed'])}",
                  f"- Unneeded review: {_ids(r['unneeded'])}", f"- Lost: {_ids(r['lost'])}",
                  f"- Wrong approvals: {_ids(r['approvals_wrong'])}"]
        lines += [f"- {doc} `{field}`: got {got!r}, label {want!r}" for doc, field, got, want in r["wrong_fields"]]
    names = list(runs)
    for other in names[:-1]:
        c = compare(labels, runs[other], runs[names[-1]])
        if c["documents"]:
            lines.append("")
            lines.append(
                f"**{other} against {names[-1]}**, on the {c['documents']} problem documents both processed: "
                f"only {other} missed {len(c['only_first_missed'])}, only {names[-1]} missed "
                f"{len(c['only_second_missed'])}. Chance of that if they were equally good: {c['chance']:.1%}."
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score saved predictions. Makes no requests.")
    parser.add_argument("--labels", required=True)
    parser.add_argument("--run", action="append", required=True, metavar="NAME=PREDICTIONS",
                        help="repeat for each version; each is compared with the last")
    parser.add_argument("--model", default=None, help="model the runs used, to price their tokens")
    parser.add_argument("--examples", default="", help="labelled documents that were in the prompt, comma-separated")
    args = parser.parse_args(argv)
    labels = load(args.labels)
    examples = [doc for doc in args.examples.split(",") if doc]
    if set(examples) - set(labels):
        parser.error(f"--examples has documents without a label: {sorted(set(examples) - set(labels))}")
    runs = {}
    for item in args.run:
        name, _, path = item.partition("=")
        if not path or name in runs:
            parser.error(f"--run needs a different NAME=PREDICTIONS each time, got {item!r}")
        runs[name] = load(path)
    sys.stdout.reconfigure(encoding="utf-8")
    print(report(labels, runs, args.model, examples), end="")


if __name__ == "__main__":
    main()
