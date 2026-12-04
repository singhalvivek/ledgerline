"""Capture both raw model replies (extract, then verify) for one document. Evidence only.

Runs the pipeline's own extract() with the configured client and saves each reply untouched.
Two requests at most. Run from backend/ (via WSL):
    .venv/bin/python ../submission/evidence/after_risk1/capture_both_replies.py \
        ../data/invoices/dev/dev_023.eml ../data/reference ../submission/evidence/after_risk1
"""
import sys
from pathlib import Path

from ledgerline import extraction
from ledgerline.reference import load_reference

doc, ref_dir, out_dir = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
real = extraction.get_client()


class Recorder:
    calls = 0

    def complete(self, *args, **kwargs):
        response = real.complete(*args, **kwargs)
        Recorder.calls += 1
        name = f"{doc.stem}_raw_reply_{Recorder.calls}.txt"
        (out_dir / name).write_text(response.text, encoding="utf-8")
        print(f"--- {name} ({response.input_tokens} in, {response.output_tokens} out)\n{response.text}")
        return response


extraction.get_client = Recorder
extraction.extract(doc.read_text(encoding="utf-8"), load_reference(ref_dir))
