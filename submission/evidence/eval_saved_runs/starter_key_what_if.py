"""How many of the starter's misses come from asking for `requires_review` but showing `needs_review`?

Uses the replies saved in before_risk2, where the prompt's examples had been corrected to `requires_review` and the rest
of the prompt was the starter's. Routes each document the starter's way: by the model's last reply alone.
No requests. Run from backend/:  python ../submission/evidence/eval_saved_runs/starter_key_what_if.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from ledgerline.extraction import parse_json_reply


def rows(path):
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


labels = {row["document_id"]: row["expected"]["needs_review"] for row in rows("data/ground_truth/dev.jsonl")}
last = {row["document_id"]: parse_json_reply(row["text"])  # the second call's reply replaces the first's
        for row in rows("submission/evidence/before_risk2/predictions_dev.jsonl.replies")}
review = {doc: bool(reply.get("requires_review", False)) for doc, reply in last.items()}
missed = sorted(d for d in labels if labels[d] and not review[d])
unneeded = sorted(d for d in labels if not labels[d] and review[d])
print(f"needed review, went to ready: {len(missed)} of {sum(labels.values())} {missed}")
print(f"good, went to review: {len(unneeded)} of {len(labels) - sum(labels.values())} {unneeded}")
