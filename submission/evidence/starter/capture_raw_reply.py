"""Capture the model's raw reply to the starter's first (extraction) call for one document.

Evidence only: uses the unmodified starter code to build the exact prompt the starter sends,
makes ONE request with the configured client, and saves the reply text untouched.

Run from backend/ (via WSL):
    .venv/bin/python ../submission/evidence/starter/capture_raw_reply.py \
        ../data/invoices/dev/dev_005.eml ../data/reference ../submission/evidence/starter
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from ledgerline.config import get_settings
from ledgerline.extraction import SYSTEM_PROMPT, build_extraction_prompt
from ledgerline.llm import get_client
from ledgerline.reference import load_reference

doc_path, ref_dir, out_dir = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
doc_id = doc_path.stem

prompt = build_extraction_prompt(doc_path.read_text(encoding="utf-8"), load_reference(ref_dir))
settings = get_settings()
resp = get_client().complete(SYSTEM_PROMPT, prompt)  # same call and defaults as extraction.extract()

(out_dir / f"{doc_id}_raw_reply.txt").write_text(resp.text, encoding="utf-8")

try:
    json.loads(resp.text)
    parse_result = "ok"
except Exception as exc:  # the starter does json.loads(first.text) with no cleanup
    parse_result = f"{type(exc).__name__}: {exc}"

meta = {
    "captured_at": datetime.now(timezone.utc).isoformat(),
    "document": str(doc_path.name),
    "provider": settings.llm_provider,
    "model": resp.model,
    "base_url": settings.openai_base_url,
    "prompt_sha256": hashlib.sha256((SYSTEM_PROMPT + "\n" + prompt).encode()).hexdigest(),
    "prompt_chars": len(SYSTEM_PROMPT) + len(prompt),
    "input_tokens": resp.input_tokens,
    "output_tokens": resp.output_tokens,
    "latency_ms": resp.latency_ms,
    "reply_chars": len(resp.text),
    "reply_starts_with": resp.text[:40],
    "starter_json_loads": parse_result,
}
(out_dir / f"{doc_id}_raw_reply.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
print(json.dumps(meta, indent=2))
